"""Run the long-polling bot with python -m antispam."""

import logging
import os
import time

from .api import ApiError, Decision, Telegram
from .bot import Bot
from .config import Config
from .store import Store

log = logging.getLogger(__name__)


def poll(bot: Bot) -> None:
    delay = 1
    next_cleanup = 0
    while True:
        if time.monotonic() >= next_cleanup:
            bot.store.prune()
            next_cleanup = time.monotonic() + 60
        try:
            updates = bot.telegram.updates(bot.store.offset())
        except ApiError as error:
            if error.status in {401, 404}:
                raise SystemExit(
                    "Telegram rejected the bot token. Check TELEGRAM_BOT_TOKEN."
                ) from None
            if error.status == 409:
                raise SystemExit(
                    "Polling conflict. Check for a webhook or another poller."
                ) from None
            wait = max(delay, error.retry_after)
            log.warning("Polling failed error=%s retry_in=%ss", error, wait)
            time.sleep(wait)
            delay = min(delay * 2, 30)
            continue
        delay = 1
        for update in updates:
            bot.process(update)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        config = Config.from_env(os.environ)
    except ValueError as error:
        raise SystemExit(f"Configuration error: {error}") from None
    os.umask(0o077)
    store = Store(config.database)
    try:
        log.info(
            "Starting provider=%s model=%s join_threshold=%g message_threshold=%g "
            "profile_action=%s action=%s",
            config.provider,
            config.model,
            config.threshold_for("join"),
            config.threshold_for("message"),
            config.action_for("join"),
            config.action,
        )
        poll(Bot(config, store, Telegram(config.token), Decision(config)))
    except KeyboardInterrupt:
        log.info("Stopped")
    finally:
        store.db.close()


if __name__ == "__main__":
    main()
