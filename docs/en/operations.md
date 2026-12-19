# Operations and troubleshooting

[Home](../../README.md) · [简体中文](../zh-CN/operations.md)

Check whether the bot is receiving updates, then whether the model is responding, then whether Telegram allows the configured action. This order helps distinguish missing updates from a low spam score or a failed deletion.

## Inspect the running service

```sh
docker compose ps
docker compose logs --tail 100 bot
```

With local Python, inspect the terminal running the bot. Look for these messages in order.

| Log entry | What it confirms |
| --- | --- |
| `Starting provider=… model=… join_threshold=… message_threshold=… profile_action=… action=…` | The process opened the database. Check the model, both thresholds and both actions after each deployment. |
| `Review … stage=join number=0` | The bot saw a join and received a valid model probability. |
| `Review … stage=message number=…` | A message consumed a slot and the model answered. The number is per member and group. |
| `spam=True` | The score reached the threshold. Log mode stops here. |
| `Moderated … action=…` | The Telegram moderation call succeeded. |
| `Skipping moderation after membership change` | The user left or became an administrator or owner before the action. |

The bot logs numeric chat, user and message IDs. It omits message bodies, bios and credentials. Redact identifiers when sharing logs. Use `docker compose config --quiet` for validation to avoid printing resolved secrets.

## Troubleshooting

| Symptom | First checks |
| --- | --- |
| `Configuration error` at startup | Check [variable names and ranges](setup.md). Supply the full URL and deployment or route name when required. Clear old provider overrides and reload the environment. |
| `Telegram rejected the bot token` | Verify the BotFather token in `TELEGRAM_BOT_TOKEN`. A model key belongs in `DECISION_API_KEY`. |
| `Polling conflict` | Stop other pollers using this token. Check for an existing [webhook](https://core.telegram.org/bots/api#getwebhookinfo). The bot never removes one automatically. Coordinate the handover before changing it. |
| No join review | Check admin status, the signed group ID and the allowlist. Test a new admission with a human account. A pending request and activity from existing members do not start screening. |
| Join review works, messages missing | Check for a completed five-message run, anonymous posting, edits, an earlier ban or a promotion. Use a new plain text message from the same account in the same group. |
| Missing bio or avatar | Telegram can omit the bio. Check the optional Invite users permission for request fallback. Avatars always stay empty in this version. |
| `Decision unavailable` with HTTP 401, 403 or 404 | Check the model key, workspace, region, endpoint path and model access. Run [prediction on synthetic samples](evaluation.md) to isolate the provider. |
| `Invalid spam probability from Decision` | Check that the endpoint uses the selected [provider format](providers.md). Refusals and malformed responses skip enforcement. A chat completion endpoint cannot supply the expected decision fields. |
| `Moderation failed` | Check Delete messages or Ban users rights. For deletion also check [Telegram's message deletion limits](https://core.telegram.org/bots/api#deletemessage). Check `PROFILE_ACTION` separately for profile bans. |
| SQLite cannot open or write the database | Verify the mounted directory, available space and permissions. The container uses UID 10001 and needs directory access to create SQLite journal files. |

## Recovery and retries

- The bot processes updates sequentially. Telegram long polling waits up to 30 seconds for updates. A quiet group can have long gaps between log entries. Slow model calls can delay subsequent reviews.
- A polling error other than HTTP 401, 404 or 409 triggers a retry after 1, 2, 4, 8, 16 and then 30 seconds. A longer provider-requested delay takes precedence. A successful poll resets the delay.
- For a transport error, HTTP 408, 429 or a server error, the model client retries once when the requested delay is at most two seconds. It waits at least half a second. Failed message reviews still count toward five. There is no automatic retry of a deletion or ban.
- SQLite commits the update cursor with the membership changes. A crash before commit can replay an external request that already succeeded. After six days without a saved update the bot polls from offset zero to accommodate Telegram's [update ID behavior](https://core.telegram.org/bots/api#update). It does not fetch group history.
- When a group upgrades to a supergroup, the bot moves progress on receiving the migration events. Update `ALLOWED_CHAT_IDS` to include the new ID. A message in an excluded group is ignored before any migration handling.

## Back up and recover SQLite

Compose keeps the database on the named `state` volume. [Stopping the stack](https://docs.docker.com/reference/cli/docker/compose/down/) with `docker compose down` preserves that volume. Avoid the volume removal option if you need the data.

The following command uses [SQLite's backup API](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup) to create a consistent, uniquely named copy next to the database. It checks the copy and prints its path. Use it while the Compose bot is running and there is room for a second database. With local Python, load the same environment as the bot and replace `docker compose exec -T bot python -` with `python3 -`.

```sh
docker compose exec -T bot python - <<'PY'
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

os.umask(0o077)
source = Path(os.getenv("DATABASE_PATH", "data/antispam.sqlite3")).resolve()
target = source.with_name(f"backup-{time.time_ns()}.sqlite3")
with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
    with closing(sqlite3.connect(target)) as copy:
        db.backup(copy)
        if copy.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise SystemExit("Backup verification failed")
print(target)
PY
```

Copy the printed path to protected storage outside the volume. With Compose, use `docker compose cp bot:/app/data/backup-NUMBER.sqlite3 ./` with the actual name. Backups may contain earlier profiles and excerpts. Set a retention period and remove expired copies according to your policy.

To recover, stop the bot and place a verified copy at a **new writable path** on the persistent volume. Preserve the previous database and its journal files separately. Set `DATABASE_PATH` to the new path, [recreate the service](https://docs.docker.com/reference/cli/docker/compose/up/) in log mode, and verify a fresh join. A backup restores only the progress saved at the time it was made.

## Run the test suite

```sh
python3 -m unittest -v
```

The tests use temporary databases, synthetic records and a loopback HTTP server. They require no Telegram token or paid model calls. If the environment disallows local sockets, the HTTP checks are skipped. A passing suite does not confirm live provider access or Telegram permissions.

---

[Setup and configuration](setup.md) · [Decision providers](providers.md) · [Screening and privacy](screening.md) · [Model evaluation](evaluation.md)
