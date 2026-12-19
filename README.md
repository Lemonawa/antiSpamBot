# Telegram newcomer anti-spam bot

The bot checks a new group member's profile once, then checks each of their **first five messages**. It stops after message five. An existing member who starts talking after the bot is installed never enters the screening window without a join event.

The default mode logs scores and takes no enforcement action. The bot asks one yes/no question per review using the selected provider's native decision API. It runs on Python 3.11+ with SQLite and has no third-party runtime dependencies.

## Setup

1. Create a bot with [BotFather](https://t.me/BotFather) and add it as an administrator in a test group. Telegram requires admin status for [membership updates](https://core.telegram.org/bots/api#update). [Bot administrators receive group messages](https://core.telegram.org/bots/faq#what-messages-will-my-bot-get) even with privacy mode enabled.
2. Get a [TypeSafe API key](https://typesafe.ai/) or [choose another provider](#decision-providers). The configured provider receives the selected profile and message content even in log mode. Choose a provider and groups where you are comfortable sharing this data.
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
| `DECISION_PROVIDER` | `systemone` | Selects the request format, authentication and response parser |
| `DECISION_API_KEY` | Required for hosted presets | Raw key or token, without a header name or Bearer prefix |
| `DECISION_URL` | Provider default | Full inference endpoint, including the path |
| `DECISION_MODEL` | Provider default | Model ID, deployment name or route name |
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

## Decision providers

Select one provider in `.env`. When switching from an older installation, remove previous `DECISION_URL` and `DECISION_MODEL` overrides first. Replace the key with the selected provider's key. Restart the bot after editing. For example, these two settings select Gemini Decision 2.

```dotenv
DECISION_PROVIDER=gemini
DECISION_API_KEY=your_google_ai_studio_key
```

| `DECISION_PROVIDER` | Default model | Setup |
| --- | --- | --- |
| [`systemone` or `typesafe`](https://docs.typesafe.ai/models) | `jev-1.16.0` | Uses TypeSafe by default. Existing configurations without a provider keep working. |
| [`perplexity`](https://docs.perplexity.ai/docs/decisions/decisions) | `pplx-decider-v1.3` | Set `DECISION_MODEL=pplx-decider-flash-v1.3` for Flash. |
| [`openai`](https://developers.openai.com/api/docs/guides/decisions) | `gpt-6-luna` | Sends JSON evidence in the user input and reads the named predicate probability. Refusals skip enforcement. |
| [`gemini`](https://aistudio.google.com/docs/decisions-api) | `gemini-decision-2` | Uses the Gemini Decisions API with `x-goog-api-key`. The bot reads `noul` for the probability of spam. |
| [`doubao`](https://docs.volcengine.com/docs/ark/decision-model?lang=zh) | `doubao-seed-2-1-lite-260915` | Uses the Beijing Ark endpoint with the System One beta header. Supports a custom endpoint ID as the model. |
| [`bailian`](https://help.aliyun.com/zh/model-studio/decision-model-api) | `decision-model` | Set your workspace URL and matching regional DashScope key. |
| [`microsoft`](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/how-to/use-foundry-models-microsoft-decision) | Set deployment name | Set your Foundry URL and `DECISION_MODEL` to the deployment name for Microsoft-Decision-1.1. Uses the `api-key` header. |
| [`cloudflare`](https://developers.cloudflare.com/workers-ai/models/clef-2/) | `clef-2` | Set your account's Workers AI URL and API token. Match the model selector to the URL. |
| [`tencent`](https://cloud.tencent.com/document/product/1829/139684) | Set route name | Set your CMR instance URL and `DECISION_MODEL` to its logical model name. Use a CMR key and a route returning typed `noul` answers. |
| [`strands`](https://github.com/strands-labs/strands-decider/blob/main/docs/inference.md) | Server checkpoint | Start Strands Decider separately. Defaults to `http://127.0.0.1:8000/v1/systemone` with an empty key. The server selects the model. |

For account-specific endpoints, use the matching URL template and replace the uppercase placeholders with your own values.

| Provider | `DECISION_URL` |
| --- | --- |
| Bailian | `https://WORKSPACE_ID.cn-beijing.maas.aliyuncs.com/compatible-mode/v1/systemone` |
| Microsoft | `https://RESOURCE.services.ai.azure.com/providers/microsoft/v1/systemone` |
| Cloudflare | `https://api.cloudflare.com/client/v4/accounts/ACCOUNT_ID/ai/run/@cf/cloudflare/clef-2` |
| Tencent | `https://CMR_HOST/v1/decisions` |

For a self-hosted [System One](https://api.typesafe.ai/openapi.json) service, select `systemone`, set the full URL and model ID, and leave the key empty if the server accepts anonymous requests. Use HTTPS for remote endpoints. Inside Docker, loopback refers to the bot container. Use a reachable service address when the model runs elsewhere.

The same [spam criteria](antispam/providers.py) apply to every provider. The bot never retries with another provider. A high confidence in a negative answer still means low spam probability. Recheck your threshold in log mode whenever you change providers or models.

## Compare models without Telegram

The [sample file](examples/reviews.jsonl) contains eight synthetic join and message reviews. Each JSON line contains a boolean `spam` label and a `state` object. These examples test the integration. Use a larger representative set to calibrate a production threshold.

Load your provider settings as in [Local Python](#local-python). No Telegram token is required. **Predict sends each state to the selected provider and may incur charges.** The labels stay local. Save the results under a distinct filename for each model. The output contains only labels, probabilities, latency and available token counts.

```sh
python3 -m antispam.evaluate predict examples/reviews.jsonl > scores.jsonl
python3 -m antispam.evaluate report scores.jsonl --threshold 0.98
python3 -m antispam.evaluate report scores.jsonl --threshold 0.95 --price-per-million 0.10
```

With Docker Compose, build the image first and redirect the predictions to a file on the host.

```sh
docker compose build bot
docker compose run --rm -T bot python -m antispam.evaluate predict examples/reviews.jsonl > scores.jsonl
docker compose run --rm -T -v "$PWD/scores.jsonl:/app/scores.jsonl:ro" bot python -m antispam.evaluate report scores.jsonl
```

`report` works offline. It computes false positive and false negative rates and median request latency. The optional unit price is in your chosen currency per million input tokens. The cost estimate uses reported input totals and ignores caching, retries and other charges. Missing usage produces a null estimate. A provider failure stops prediction with the example number. Only compare complete runs.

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
