# Telegram newcomer anti-spam bot

The bot checks a new group member's profile once, then checks each of their **first five messages**. It stops after message five. An existing member who starts talking after the bot is installed never enters the screening window without a join event.

The default mode logs scores and takes no enforcement action. The bot uses the [System One API](https://api.typesafe.ai/docs) and a single `noul` question to get a spam probability. It runs on Python 3.11+ with SQLite and has no third-party runtime dependencies.

## Setup

1. Create a bot with [BotFather](https://t.me/BotFather) and add it as an administrator in a test group. Telegram requires admin status for [membership updates](https://core.telegram.org/bots/api#update). [Bot administrators receive group messages](https://core.telegram.org/bots/faq#what-messages-will-my-bot-get) even with privacy mode enabled.
2. Get a [TypeSafe API key](https://typesafe.ai/) or choose a compatible provider below. The configured provider receives the selected profile and message content even in log mode. Choose a provider and groups where you are comfortable sharing this data.
3. Copy the example settings, then edit `.env` to set `TELEGRAM_BOT_TOKEN` and `DECISION_API_KEY`. Set `ALLOWED_CHAT_IDS` to your test group ID if the bot belongs to other groups.

```sh
cp .env.example .env
chmod 600 .env
```

### Docker Compose

```sh
docker compose up -d --build
docker compose logs -f bot
```

Compose reads `.env` and keeps the database under `/app/data` in the named `state` volume. Run `docker compose up -d` after changing the settings. Use `docker compose down` to stop and keep the volume.

### Local Python

From the repository root, load your own shell-compatible settings and start the bot.

```sh
set -a
. ./.env
set +a
python3 -m antispam
```

Run a single instance per bot token with its own database. The bot uses [long polling](https://core.telegram.org/bots/api#getupdates). A conflicting webhook or second poller causes it to exit. It leaves existing webhook settings untouched.

### Check a test group

Keep `SPAM_ACTION=log`. Join with a regular test account and send six messages. Look for one `stage=join` line followed by `stage=message` lines numbered 1 through 5. The sixth message should produce no review. Compare scores against genuine conversation and example promotions before enabling enforcement.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | Required | BotFather token |
| `DECISION_API_KEY` | Required for TypeSafe | Bearer key for the configured endpoint. Leave empty for an unauthenticated local server. |
| `DECISION_URL` | `https://api.typesafe.ai/v1/systemone` | Complete inference endpoint |
| `DECISION_MODEL` | `jev-1.16.0` | [Pinned model version](https://docs.typesafe.ai/models) |
| `ALLOWED_CHAT_IDS` | Empty | All groups, or a comma-separated list such as `-1001234567890,-987654321` |
| `SPAM_THRESHOLD` | `0.98` | Flag probabilities at or above this value. Accepts values greater than zero and at most one. |
| `SPAM_ACTION` | `log` | One of the modes below |
| `DATABASE_PATH` | `data/antispam.sqlite3` | SQLite file. Keep it inside the mounted directory when using Compose. |

| Action | Flagged profile | Flagged message | Additional Telegram rights |
| --- | --- | --- | --- |
| `log` | Log only | Log only | None |
| `delete` | Log only | [Delete the triggering message](https://core.telegram.org/bots/api#deletemessage) and continue screening | Delete messages |
| `ban` | Ban the member | Ban the member | Ban users |

**Ban mode can remove message history.** The bot calls [banChatMember](https://core.telegram.org/bots/api#banchatmember) with `revoke_messages=true` and no expiry. A successful ban ends screening. Before taking action the bot checks that the user is still a regular member. The default threshold is a starting point. It has not been calibrated on your group.

### Other Decision providers

For [Alibaba Cloud Model Studio](https://help.aliyun.com/zh/model-studio/decision-model-api), replace the workspace ID and region, and use the matching DashScope key as `DECISION_API_KEY`.

```dotenv
DECISION_URL=https://YOUR_WORKSPACE_ID.cn-beijing.maas.aliyuncs.com/compatible-mode/v1/systemone
DECISION_MODEL=decision-model
```

A self-hosted endpoint must accept a JSON POST with `model`, a structured `state`, and `questions.spam` using [the System One schema](https://api.typesafe.ai/openapi.json). Use HTTPS for remote endpoints. The expected answer looks like this.

```json
{"answers":{"spam":{"type":"noul","noul":0.04}}}
```

## Screening rules

- A transition into membership or a `new_chat_members` service message starts a window per group and user. Duplicate join notifications share one window. Leaving, becoming an administrator or removing the bot clears relevant state. Rejoining starts a fresh window. A new join over two minutes later can also replace stale state after a missed departure.
- A join review includes first name, last name, username and the bio when available. [getChat](https://core.telegram.org/bots/api#getchat) may fail or omit the [optional private bio](https://core.telegram.org/bots/api#chatfullinfo). The bot falls back to a recent [join request](https://core.telegram.org/bots/api#chatjoinrequest) bio, then to `null`. The reserved `avatar` field is always `null`. No media files are downloaded.
- The optional **Invite users** right lets the bot receive join requests. Requests alone never start screening. Keep admission with human admins. If Telegram sends an assigned [join request query](https://core.telegram.org/bots/api#answerchatjoinrequestquery), the bot returns it to the admin queue.
- Each distinct new user message counts once, including commands, forwards, stickers and media without captions. Each album item has its own message ID. Text, captions, hidden links, button destinations, poll options and available media descriptions help the model judge the current message in context. Long inputs keep the first 3,000 and last 2,000 characters. Bots, anonymous senders, service messages, edits, private chats and channels do not consume slots.
- The bot retries a transient Decision failure once if the requested delay is at most two seconds. A failed or malformed result never triggers enforcement. The message still consumes its slot, so an outage cannot move screening beyond the fifth message.

## State and operations

SQLite commits the polling cursor and each membership change together. Processing is sequential, so a slow provider can delay subsequent reviews. Telegram may replay an unfinished update after a crash. An external request that finished just before the local commit can run again.

The database holds pending request bios for up to a day. Active windows keep the bio and up to four 512-character message excerpts for the first day after joining. Periodic cleanup clears expired content while preserving progress for quiet users. After the fifth message the bot clears the bio, excerpts and message IDs. A short-lived join record suppresses duplicate notifications. Protect the database, its journal and backups. Logs include numeric IDs, scores and actions but omit message text, bios and credentials.

## Tests

```sh
python3 -m unittest -v
```

Tests use temporary databases and synthetic updates. The HTTP integration test uses a loopback server and skips itself when local sockets are disabled. No live bot or model credentials are required.
