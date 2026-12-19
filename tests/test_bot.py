import json
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, call, patch

from antispam.api import ApiError, Decision, Telegram
from antispam.bot import Bot
from antispam.config import Config
from antispam.store import DAY, Store

CHAT = -1001234567890
USER = {
    "id": 5421000000,
    "first_name": "Ada",
    "last_name": "Smith",
    "username": "ada",
    "is_bot": False,
}
OTHER = {"id": 456, "first_name": "Bob", "is_bot": False}
ROBOT = {"id": 789, "first_name": "Bot", "is_bot": True}
MEMBER = (CHAT, USER["id"])


class BotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = Config("token", "key", database=Path(temp.name) / "state.sqlite3")
        self.now = int(time.time())
        self.seq = 100
        self.telegram = Mock(spec=Telegram)
        self.telegram.call.return_value = {"bio": "Hiking", "status": "member"}
        self.decision = Mock(spec=Decision)
        self.decision.probability.return_value = 0.01
        self.start()

    def start(self, **options):
        self.config = replace(self.config, **options)
        self.store = Store(self.config.database)
        self.addCleanup(self.store.db.close)
        self.bot = Bot(self.config, self.store, self.telegram, self.decision)

    @property
    def reviews(self):
        return [args[0] for args, _ in self.decision.probability.call_args_list]

    def push(self, kind, chat=CHAT, chat_type="supergroup", **data):
        self.seq += 1
        update = {
            "update_id": self.seq,
            kind: {"chat": {"id": chat, "type": chat_type}, "date": self.now, **data},
        }
        self.bot.process(update)
        return update

    def join(self, user=USER, old="left", new="member", chat=CHAT, **attrs):
        return self.push(
            "chat_member",
            chat,
            old_chat_member={"status": old, "user": user},
            new_chat_member={"status": new, "user": user, **attrs},
            **{"from": OTHER},
        )

    def send(self, user=USER, chat=CHAT, mid=None, kind="message", **content):
        return self.push(
            kind,
            chat,
            message_id=mid or self.seq + 1,
            **{"from": user},
            **content,
        )

    def test_one_profile_and_exactly_five_messages(self):
        self.send(text="Existing member")
        self.join()
        self.send(new_chat_members=[USER])
        for i in range(1, 8):
            self.send(text=f"Message {i}")
        first, *later = self.reviews
        self.assertEqual(
            first,
            {
                "stage": "join",
                "profile": {
                    "first_name": "Ada",
                    "last_name": "Smith",
                    "username": "ada",
                    "bio": "Hiking",
                    "avatar": None,
                },
            },
        )
        self.assertEqual([r["message_number"] for r in later], [1, 2, 3, 4, 5])
        self.assertEqual(
            [r["message"]["text"] for r in later], [f"Message {i}" for i in range(1, 6)]
        )
        self.assertEqual([len(r["previous_messages"]) for r in later], [0, 1, 2, 3, 4])
        for state in later:
            self.assertNotIn("profile", state)
        self.assertIsNone(self.store.watch(MEMBER))
        row = self.store.db.execute("SELECT bio, ids, history FROM watches").fetchone()
        self.assertEqual(row, (None, None, None))
        self.telegram.call.assert_called_once_with("getChat", chat_id=USER["id"])

    def test_service_join_first_and_independent_windows(self):
        self.send(new_chat_members=[USER, OTHER, ROBOT], chat_type="group")
        self.send(text="One")
        self.join()
        self.join(chat=-987)
        self.send(OTHER, text="Other user")
        self.send(chat=-987, text="Other group")
        self.send(text="Two")
        self.assertEqual(
            [r.get("message_number") for r in self.reviews], [None, None, 1, None, 1, 1, 2]
        )
        self.assertEqual(self.reviews[-1]["previous_messages"][0]["text"], "One")

    def test_restart_replay_and_duplicate_message_ids(self):
        join = self.join()
        for i in range(3):
            last = self.send(text="Part", mid=30 + i)
        self.store.db.close()
        self.start()
        self.assertEqual(self.store.offset(), last["update_id"] + 1)
        self.bot.process(join)
        self.bot.process(last)
        self.send(mid=30, text="Replay")
        for _ in range(4):
            self.send(text="Next")
        self.assertEqual(len(self.reviews), 6)
        self.assertEqual(len(self.reviews[-1]["previous_messages"]), 4)

    def test_new_join_after_a_missed_departure_discards_old_context(self):
        self.join()
        self.send(text="Previous membership")
        self.now += 2 * DAY
        self.join()
        self.send(text="First message on return")
        self.assertEqual(self.reviews[-1]["message_number"], 1)
        self.assertEqual(self.reviews[-1]["previous_messages"], [])

    def test_partial_join_rolls_back_with_cursor(self):
        self.decision.probability.side_effect = RuntimeError("Interrupted")
        with self.assertRaises(RuntimeError):
            self.join()
        self.assertEqual(self.store.offset(), 0)
        self.assertIsNone(self.store.watch(MEMBER))
        self.decision.probability.side_effect = None
        self.join()
        self.assertIsNotNone(self.store.watch(MEMBER))

    def test_accept_randomized_update_ids_after_a_week_of_inactivity(self):
        self.join()
        self.seq = 1
        with patch("time.time", return_value=self.now + DAY * 8):
            self.assertEqual(self.store.offset(), 0)
            self.send(text="First")
            self.assertEqual(self.store.offset(), 3)
        self.assertEqual(self.reviews[-1]["message_number"], 1)

    def test_skip_unrelated_updates_and_non_members(self):
        self.bot.config = replace(self.config, chat_ids=frozenset({CHAT}))
        self.join(ROBOT)
        self.join(chat=-452)
        self.join(new="administrator")
        self.join(old="administrator")
        self.join(new="restricted", is_member=False)
        self.send(new_chat_members=[USER], chat_type="private")
        self.send(new_chat_members=[USER], chat_type="channel")
        self.join(new="restricted", is_member=True)
        self.send(kind="edited_message", text="Edited")
        self.send(text="Anonymous", sender_chat={"id": CHAT})
        self.send(text="Stale", date=self.now - 1)
        self.send(pinned_message={"text": "Service"})
        self.send(ROBOT, text="Bot")
        self.send(OTHER, text="Stranger")
        self.send(text="First")
        self.assertEqual(len(self.reviews), 2)
        self.assertEqual(self.reviews[-1]["message_number"], 1)

    def test_leave_promotion_rejoin_and_bot_removal(self):
        self.join()
        self.send(text="Before")
        self.join(old="member", new="left")
        self.send(text="Outside")
        self.join()
        self.send(text="After")
        self.join(old="member", new="administrator")
        self.send(text="Admin")
        self.send(OTHER, new_chat_members=[USER])
        self.push("my_chat_member", new_chat_member={"status": "kicked"})
        self.send(text="Ignored")
        self.assertEqual([r.get("message_number") for r in self.reviews], [None, 1, None, 1, None])
        self.assertIsNone(self.store.watch(MEMBER))

    def test_join_request_is_only_a_bio_fallback(self):
        self.push("chat_join_request", bio="Request bio", query_id="q", **{"from": USER})
        self.assertEqual(self.reviews, [])
        self.telegram.call.assert_called_once_with(
            "answerChatJoinRequestQuery", chat_join_request_query_id="q", result="queue"
        )
        self.telegram.call.side_effect = ApiError("HTTP 400", 400)
        self.join()
        self.join(OTHER)
        self.assertEqual(self.reviews[0]["profile"]["bio"], "Request bio")
        self.assertIsNone(self.reviews[1]["profile"]["bio"])
        self.assertIsNone(self.reviews[1]["profile"]["username"])
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM requests").fetchone()[0], 0)

    def test_media_counts_once_without_raw_files_or_other_senders(self):
        self.join()
        self.send(
            photo=[{"file_id": "SECRET"}],
            live_photo={},
            caption="Read",
            caption_entities=[{"type": "text_link", "url": "https://example.org"}],
            reply_to_message={"text": "SECRET"},
            forward_origin={"sender_user": OTHER},
        )
        self.send(sticker={"file_id": "SECRET"})
        self.send(poll={"question": "Pick", "options": [{"text": "A"}, {"text": "B"}]})
        self.send(
            rich_message={"blocks": [{"text": {"text": "Rich"}, "url": "https://example.net"}]}
        )
        self.send(
            text="Tap",
            reply_markup={"inline_keyboard": [[{"text": "Go", "url": "https://t.me/test"}]]},
        )
        self.send(text="SECRET")
        messages = [r["message"] for r in self.reviews[1:]]
        self.assertEqual(
            [m["kind"] for m in messages], ["live_photo", "sticker", "poll", "rich_message", "text"]
        )
        self.assertTrue(messages[0]["forwarded"])
        self.assertEqual(messages[0]["text"], "Read\nhttps://example.org")
        self.assertEqual(messages[2]["text"], "Pick\nA\nB")
        self.assertIn("Rich", messages[3]["text"])
        self.assertIn("https://t.me/test", messages[4]["text"])
        for hidden in ["SECRET", str(USER["id"]), str(CHAT), "Bob"]:
            self.assertNotIn(hidden, json.dumps(self.reviews))

    def test_context_expiry_keeps_the_five_message_limit(self):
        self.join()
        self.send(text="Original")
        self.push("chat_join_request", bio="Unused", **{"from": OTHER})
        with patch("time.time", return_value=self.now + DAY + 1):
            self.store.prune()
            self.assertEqual(
                self.store.db.execute("SELECT count(*) FROM requests").fetchone()[0], 0
            )
            for _ in range(5):
                self.send(text="Later")
        self.assertEqual(len(self.reviews), 6)
        self.assertNotIn("profile", self.reviews[-1])
        self.assertEqual(self.reviews[-1]["previous_messages"], [])

    def test_supergroup_migration_preserves_progress(self):
        self.join()
        self.send(text="First")
        self.send(migrate_to_chat_id=-234)
        self.send(chat=-234, migrate_from_chat_id=CHAT)
        self.send(chat=-234, text="Second")
        self.assertEqual(self.reviews[-1]["message_number"], 2)
        self.assertIsNone(self.store.watch(MEMBER))

    def test_default_logs_high_scores_without_exposing_content(self):
        self.decision.probability.return_value = 1.0
        with self.assertLogs("antispam.bot", level="INFO") as logs:
            self.join()
            self.send(text="Secret text")
        self.assertIn("spam=True", logs.output[-1])
        self.assertNotIn("Secret text", str(logs.output))
        self.telegram.call.assert_called_once_with("getChat", chat_id=USER["id"])

    def test_flash_logs_messages_and_profiles_at_separate_thresholds(self):
        self.bot.config = Config("token", "key", provider="perplexity")
        self.decision.probability.return_value = 0.50
        with self.assertLogs("antispam.bot") as logs:
            self.join()
            self.send(text="Post")
        self.assertIn("spam=False threshold=0.9", logs.output[0])
        self.assertIn("spam=True threshold=0.5", logs.output[1])
        self.telegram.call.assert_called_once_with("getChat", chat_id=USER["id"])

    def test_profile_ban_requires_no_message_and_ends_the_watch(self):
        self.bot.config = replace(
            self.config, action="delete", profile_action="ban", profile_threshold=0.95
        )
        self.decision.probability.return_value = 0.95
        self.join({**USER, "first_name": "Join now", "last_name": "Paid offers"})
        self.send(text="Hello")
        self.assertEqual([r["stage"] for r in self.reviews], ["join"])
        self.assertEqual(
            self.telegram.call.call_args_list,
            [
                call("getChat", chat_id=USER["id"]),
                call("getChatMember", chat_id=CHAT, user_id=USER["id"]),
                call("banChatMember", chat_id=CHAT, user_id=USER["id"], revoke_messages=True),
            ],
        )
        self.assertIsNone(self.store.watch(MEMBER))

    def test_profile_log_override_never_bans_a_greeting(self):
        self.bot.config = replace(self.config, action="ban", profile_action="log")
        self.decision.probability.side_effect = [1.0, 0.01, 1.0]
        self.join()
        self.assertIsNone(self.store.db.execute("SELECT bio FROM watches").fetchone()[0])
        self.send(text="Hello")
        self.assertNotIn("profile", self.reviews[1])
        self.telegram.call.assert_called_once_with("getChat", chat_id=USER["id"])
        self.send(text="Promotion")
        self.telegram.call.assert_called_with(
            "banChatMember", chat_id=CHAT, user_id=USER["id"], revoke_messages=True
        )

    def test_failed_profile_ban_keeps_all_five_message_slots(self):
        self.bot.config = replace(self.config, action="delete", profile_action="ban")
        self.decision.probability.side_effect = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0]
        self.telegram.call.side_effect = [
            {"bio": "Buy my ads"},
            {"status": "member"},
            ApiError("Forbidden", 403),
            {"status": "member"},
            True,
        ]
        with self.assertLogs("antispam.bot", level="WARNING"):
            self.join()
            self.send(new_chat_members=[USER])
            for i in range(1, 7):
                self.send(mid=i, text=f"Message {i}")
        self.assertEqual(len(self.reviews), 6)
        self.assertEqual(self.reviews[-1]["message_number"], 5)
        self.telegram.call.assert_called_with("deleteMessage", chat_id=CHAT, message_id=5)
        self.assertIsNone(self.store.watch(MEMBER))

    def test_upgrade_discards_old_bios_without_resetting_progress(self):
        self.join()
        self.send(text="Hello")
        with self.store.db:
            self.store.db.execute("UPDATE watches SET bio = 'old promotion'")
        self.store.db.close()
        self.start()
        self.assertIsNone(self.store.db.execute("SELECT bio FROM watches").fetchone()[0])
        self.send(text="Question")
        self.assertEqual(self.reviews[-1]["message_number"], 2)
        self.assertEqual(self.reviews[-1]["previous_messages"][0]["text"], "Hello")
        self.assertNotIn("profile", self.reviews[-1])

    def test_flash_delete_boundary_preserves_five_message_limit(self):
        self.bot.config = Config("token", "key", provider="perplexity", action="delete")
        self.decision.probability.side_effect = [1, 0.699, 0.70, 0.1, 0.1, 0.1]
        self.join()
        for mid in range(1, 7):
            self.send(mid=mid, text="Post")
        self.assertEqual(len(self.reviews), 6)
        self.assertEqual(
            self.telegram.call.call_args_list,
            [
                call("getChat", chat_id=USER["id"]),
                call("getChatMember", chat_id=CHAT, user_id=USER["id"]),
                call("deleteMessage", chat_id=CHAT, message_id=2),
            ],
        )

    def test_delete_only_the_triggering_message_and_keep_counting(self):
        self.bot.config = replace(self.config, action="delete")
        self.decision.probability.side_effect = [1, 0.98, 0.979]
        with self.assertLogs("antispam.bot"):
            self.join()
            self.send(mid=77, text="Promo")
            self.send(text="Hello")
        self.assertEqual(
            self.telegram.call.call_args_list,
            [
                call("getChat", chat_id=USER["id"]),
                call("getChatMember", chat_id=CHAT, user_id=USER["id"]),
                call("deleteMessage", chat_id=CHAT, message_id=77),
            ],
        )
        self.assertEqual(self.reviews[-1]["message_number"], 2)

    def test_opt_in_ban_stops_screening_even_with_a_second_join_event(self):
        self.bot.config = replace(self.config, action="ban")
        self.decision.probability.return_value = 0.99
        with self.assertLogs("antispam.bot"):
            self.join()
            self.send(new_chat_members=[USER])
            self.send(text="Ignored")
        self.telegram.call.assert_called_with(
            "banChatMember",
            chat_id=CHAT,
            user_id=USER["id"],
            revoke_messages=True,
        )
        self.assertEqual(len(self.reviews), 1)
        self.assertIsNone(self.store.watch(MEMBER))

    def test_never_moderate_a_promoted_member(self):
        self.bot.config = replace(self.config, action="ban")
        self.telegram.call.return_value = {"status": "administrator"}
        self.decision.probability.return_value = 1
        self.join()
        self.assertEqual(self.telegram.call.call_count, 2)
        self.assertIsNone(self.store.watch(MEMBER))

    def test_failed_ban_preserves_remaining_checks(self):
        self.bot.config = replace(self.config, action="ban")
        self.decision.probability.side_effect = [0.1, 1, 0.3]
        self.telegram.call.side_effect = [{}, {"status": "member"}, ApiError("Forbidden", 403)]
        self.join()
        with self.assertLogs("antispam.bot", level="WARNING") as logs:
            self.send(text="Flagged")
        self.assertIn("Moderation failed", logs.output[-1])
        self.send(text="Another message")
        self.assertEqual(self.reviews[-1]["message_number"], 2)

    def test_model_failure_never_extends_the_window_or_punishes_anyone(self):
        self.bot.config = replace(self.config, action="ban")
        self.decision.probability.side_effect = ApiError("Bad response")
        with self.assertLogs("antispam.bot", level="WARNING"):
            self.join()
            for _ in range(8):
                self.send(text="Content")
        self.assertEqual(len(self.reviews), 6)
        self.telegram.call.assert_called_once_with("getChat", chat_id=USER["id"])
