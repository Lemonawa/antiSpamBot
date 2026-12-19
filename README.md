# antiSpamBot

English · [简体中文](README.zh-CN.md)

A Telegram group bot that checks each newcomer's profile and **first five messages** with a decision model. It ignores later messages. SQLite keeps progress across restarts.

## Quick start

1. Create a bot with [BotFather](https://t.me/BotFather) and make it an administrator in a test group.
2. Copy [.env.example](.env.example) to `.env`. Set `TELEGRAM_BOT_TOKEN` and the [Perplexity Decider Flash 4B](https://docs.perplexity.ai/docs/decisions/decisions) API key in `DECISION_API_KEY`, or [choose another provider](docs/en/providers.md).
3. Start the bot from the repository root.

```sh
docker compose up -d --build
docker compose logs -f bot
```

**The default mode only logs scores.** It still sends selected content to the model. Set `ALLOWED_CHAT_IDS` to limit screening to specific groups.

## Documentation

[Setup and configuration](docs/en/setup.md) · [Providers](docs/en/providers.md) · [Screening and privacy](docs/en/screening.md) · [Model evaluation](docs/en/evaluation.md) · [Operations and troubleshooting](docs/en/operations.md)
