"""Newcomer lifecycle and moderation policy."""

import logging
import time

from .api import UPDATES, ApiError, Decision, Telegram
from .config import Config
from .evidence import evidence, profile
from .store import DAY, MESSAGE_LIMIT, Member, Store, Watch

log = logging.getLogger(__name__)
ADMINS = {"administrator", "creator"}


def present(member: dict) -> bool:
    status = member["status"]
    if status == "restricted":
        return member["is_member"]
    return status == "member" or status in ADMINS


class Bot:
    def __init__(self, config: Config, store: Store, telegram: Telegram, decision: Decision):
        self.config = config
        self.store = store
        self.telegram = telegram
        self.decision = decision

    def process(self, update: dict) -> None:
        # A replay after restart cannot advance a watch without its cursor.
        with self.store.db:
            if update["update_id"] < self.store.offset():
                return
            for kind in UPDATES:
                if kind in update:
                    self._dispatch(kind, update[kind])
                    break
            self.store.advance(update["update_id"])

    def _dispatch(self, kind: str, event: dict) -> None:
        chat = event["chat"]
        chat_id = chat["id"]
        if chat["type"] not in {"group", "supergroup"}:
            return
        if self.config.chat_ids and chat_id not in self.config.chat_ids:
            return
        if kind == "my_chat_member":
            if not present(event["new_chat_member"]):
                self.store.forget(chat_id)
        elif kind == "chat_join_request":
            self._request(chat_id, event)
        elif kind == "chat_member":
            new = event["new_chat_member"]
            user = new["user"]  # The actor in 'from' can be an administrator.
            if not present(new) or new["status"] in ADMINS:
                self.store.forget(chat_id, user["id"])
            elif not present(event["old_chat_member"]):
                self._join(chat_id, user, event["date"])
        elif "new_chat_members" in event:
            for user in event["new_chat_members"]:
                self._join(chat_id, user, event["date"])
        elif "left_chat_member" in event:
            self.store.forget(chat_id, event["left_chat_member"]["id"])
        elif "migrate_to_chat_id" in event:
            self.store.migrate(chat_id, event["migrate_to_chat_id"])
        elif "migrate_from_chat_id" in event:
            self.store.migrate(event["migrate_from_chat_id"], chat_id)
        elif "from" in event and "sender_chat" not in event and not event["from"]["is_bot"]:
            self._message(chat_id, event)

    def _request(self, chat: int, request: dict) -> None:
        if "query_id" in request:
            try:
                self.telegram.call(
                    "answerChatJoinRequestQuery",
                    chat_join_request_query_id=request["query_id"],
                    result="queue",
                )
            except ApiError as error:
                log.warning("Could not queue join request chat=%s error=%s", chat, error)
        user = request["from"]
        if not user["is_bot"]:
            self.store.remember_request((chat, user["id"]), request["date"], request.get("bio"))

    def _join(self, chat: int, user: dict, date: int) -> None:
        member = (chat, user["id"])
        if user["is_bot"] or not self.store.begin(member, date):
            return
        bio = self.store.take_bio(member, date)
        try:
            info = self.telegram.call("getChat", chat_id=user["id"])
            bio = info.get("bio") or bio
        except ApiError as error:
            log.debug("Profile lookup unavailable error=%s", error)
        watch = Watch(date, bio, [], [])
        if self._review(member, user, watch):
            self.store.finish(member)
        else:
            self.store.save(member, watch)

    def _message(self, chat: int, message: dict) -> None:
        user = message["from"]
        member = (chat, user["id"])
        watch = self.store.watch(member)
        if not watch or message["date"] < watch.joined or message["message_id"] in watch.ids:
            return
        current = evidence(message)
        if current is None:
            return
        watch.ids.append(message["message_id"])
        stop = self._review(member, user, watch, current)
        if stop or len(watch.ids) >= MESSAGE_LIMIT:
            self.store.finish(member)
            return
        if time.time() - watch.joined < DAY:
            watch.history.append({**current, "text": current["text"][:512]})
        self.store.save(member, watch)

    def _review(
        self, member: Member, user: dict, watch: Watch, current: dict | None = None
    ) -> bool:
        chat, user_id = member
        stage = "message" if current else "join"
        state = {"stage": stage, "profile": profile(user, watch.bio)}
        if current:
            state.update(
                message_number=len(watch.ids),
                previous_messages=watch.history.copy(),
                message=current,
            )
        message_id = watch.ids[-1] if current else None
        context = (
            f"chat={chat} user={user_id} stage={stage} number={len(watch.ids)} message={message_id}"
        )
        try:
            probability = self.decision.probability(state)
        except ApiError as error:
            log.warning("Decision unavailable %s error=%s", context, error)
            return False
        threshold = self.config.threshold_for(stage)
        spam = probability >= threshold
        log.info(
            "Review %s probability=%.5f spam=%s threshold=%g", context, probability, spam, threshold
        )
        action = self.config.action
        if not spam or action == "log" or (action == "delete" and not current):
            return False
        try:
            # Membership may have changed while the update waited in Telegram's queue.
            status = self.telegram.call("getChatMember", chat_id=chat, user_id=user_id)
            if not present(status) or status["status"] in ADMINS:
                log.info("Skipping moderation after membership change %s", context)
                return True
            if action == "ban":
                self.telegram.call(
                    "banChatMember", chat_id=chat, user_id=user_id, revoke_messages=True
                )
            else:
                self.telegram.call("deleteMessage", chat_id=chat, message_id=message_id)
            log.warning("Moderated %s action=%s", context, action)
            return action == "ban"
        except ApiError as error:
            log.warning("Moderation failed %s action=%s error=%s", context, action, error)
            return False
