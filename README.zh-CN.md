# antiSpamBot

[English](README.md) · 简体中文

Telegram 群组反垃圾机器人。入群时用决策模型检查昵称、用户名和简介里的广告，再单独检查**前五条消息**。第六条起停止检测，重启后从 SQLite 恢复进度。

## 快速启动

1. 通过 [BotFather](https://t.me/BotFather) 创建机器人，在测试群里将它设为管理员。
2. 将 [.env.example](.env.example) 复制为 `.env`，填写 `TELEGRAM_BOT_TOKEN` 和 [Perplexity Decider Flash 4B](https://docs.perplexity.ai/docs/decisions/decisions) 的 `DECISION_API_KEY`，也可以[选择其他模型服务](docs/zh-CN/providers.md)。
3. 在项目根目录运行以下命令。

```sh
docker compose up -d --build
docker compose logs -f bot
```

**默认只记录评分，不删消息、不封禁。** 此模式仍会将选取的内容发送给模型。可以用 `ALLOWED_CHAT_IDS` 限定群组，单独配置[资料广告封禁和消息删除](docs/zh-CN/screening.md)。

## 使用文档

[部署与配置](docs/zh-CN/setup.md) · [模型接入](docs/zh-CN/providers.md) · [检测规则与隐私](docs/zh-CN/screening.md) · [模型评测](docs/zh-CN/evaluation.md) · [运维与排错](docs/zh-CN/operations.md)
