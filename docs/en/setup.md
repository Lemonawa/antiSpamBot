# Setup and configuration

[Home](../../README.md) · [简体中文](../zh-CN/setup.md)

Run the commands from the repository root. Choose Docker Compose or Python. Both use [long polling](https://core.telegram.org/bots/api#getupdates) and need outbound access to Telegram and the selected model. There is no inbound port to publish. Use one running instance and one database per bot token.

## 1. Set up Telegram

Send `/newbot` to [@BotFather](https://t.me/BotFather), follow the prompts and save the token privately. Add the bot to a test group and promote it to administrator. Telegram requires that role for [membership updates](https://core.telegram.org/bots/api#update). An admin bot can receive group messages with [privacy mode](https://core.telegram.org/bots/faq#what-messages-will-my-bot-get) enabled.

| Purpose | Permission |
| --- | --- |
| Review profiles and messages in log mode | Administrator |
| Use a pending join request as a fallback source for the bio | Invite users, optional |
| Delete flagged messages | Delete messages |
| Ban flagged members | Ban users |

Start with a regular test account. Existing members do not enter screening when you promote the bot. Keep join approval with human admins.

## 2. Configure the bot

Create a private copy of the [settings template](../../.env.example). The commands preserve an existing file.

```sh
test -f .env || cp .env.example .env
chmod 600 .env
```

Edit `.env` and replace the placeholders. The template selects Perplexity's hosted Flash 4B model. See [Decision providers](providers.md) for alternatives and upgrade instructions.

```dotenv
TELEGRAM_BOT_TOKEN=YOUR_BOTFATHER_TOKEN
DECISION_PROVIDER=perplexity
DECISION_API_KEY=YOUR_PERPLEXITY_KEY
SPAM_ACTION=log
PROFILE_ACTION=log
```

**An empty allowlist includes every group the bot joins.** If you need the group ID, start with the bot in one test group only. Invite a test account and read the signed number after `chat=` in the review log. Set `ALLOWED_CHAT_IDS` to that number before adding the bot elsewhere. Log mode still sends content to the selected provider.

| Variable | Default or requirement | Meaning |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | Required to run the bot | Token from BotFather. The evaluation commands do not need it. |
| `DECISION_PROVIDER` | Template uses `perplexity` | Omitting the variable preserves `systemone` (Jev) for existing keys. |
| `DECISION_API_KEY` | Required for hosted presets | Raw key without a Bearer prefix. An anonymous local endpoint may use an empty value. |
| `DECISION_URL` | Provider default | Full HTTP(S) URL including the inference path. Some providers require your own endpoint. |
| `DECISION_MODEL` | Provider default | Model ID, deployment name or gateway route. |
| `ALLOWED_CHAT_IDS` | Empty | Comma-separated numeric IDs, for example `-1001234567890,-987654321`. Keep the minus signs. |
| `SPAM_ACTION` | `log` | Message action. Choose `log`, `delete` or `ban`. |
| `PROFILE_ACTION` | `ban` if `SPAM_ACTION=ban`, otherwise `log` | Override with `log` or `ban`. **A profile ban can happen before the first post.** See [screening](screening.md). |
| `SPAM_THRESHOLD` | [Automatic](screening.md) | Optional message cutoff, greater than 0 and at most 1. Also applies to profiles if both profile settings are omitted. |
| `PROFILE_THRESHOLD` | Automatic when `PROFILE_ACTION` is set | Override the join cutoff only. Use the same range as `SPAM_THRESHOLD`. |
| `DATABASE_PATH` | `data/antispam.sqlite3` | Relative to the working directory. The bot creates missing parent directories. |

## 3. Start one instance

### Docker Compose

Install Docker with Compose v2 or later. Compose reads `.env` and uses the [project service definition](../../compose.yaml).

```sh
docker compose config --quiet
docker compose up -d --build
docker compose logs -f bot
```

The bot runs as UID 10001 with a read-only root filesystem. The named `state` volume holds `/app/data`. Keep the database inside that directory. Press Ctrl+C to leave the log viewer. The bot keeps running.

After changing `.env`, run `docker compose up -d --force-recreate bot`. Add `--build` when the code changes. Run `docker compose down` to stop while keeping the volume.

### Local Python

Use Python 3.11 or newer with SQLite. There are no third-party runtime dependencies. Python reads the process environment. Source only your own trusted, shell-compatible `.env` file in a Bash or POSIX shell.

```sh
python3 -c 'import sqlite3, sys; print(sys.version, sqlite3.sqlite_version)'
set -a
. ./.env
set +a
python3 -m antispam
```

Ctrl+C stops the bot. After editing the file, start a fresh shell and repeat the commands so removed settings cannot survive in the environment.

## 4. Verify the first five messages

Join with a new non-bot account and send six short messages. The following log excerpts use synthetic IDs and scores.

```text
INFO Starting provider=perplexity model=pplx-decider-flash-v1.3 join_threshold=0.9 message_threshold=0.5 profile_action=log action=log
INFO Review chat=-1001234567890 user=42 stage=join number=0 message=None probability=0.01000 spam=False threshold=0.9
INFO Review chat=-1001234567890 user=42 stage=message number=1 message=21 probability=0.02000 spam=False threshold=0.5
```

Expect one join review, then message numbers 1 through 5. The sixth message produces no review. A startup line alone does not confirm that either API accepted the credentials. If reviews are missing, use the [troubleshooting guide](operations.md). Before enabling automatic actions, [evaluate the threshold](evaluation.md) on examples from your group.

---

[Decision providers](providers.md) · [Screening and privacy](screening.md) · [Model evaluation](evaluation.md) · [Operations and troubleshooting](operations.md)
