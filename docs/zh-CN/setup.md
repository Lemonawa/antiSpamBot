# 部署与配置

[首页](../../README.zh-CN.md) · [English](../en/setup.md)

以下命令都在项目根目录执行。Docker Compose 和本机 Python 任选一种。机器人通过[长轮询](https://core.telegram.org/bots/api#getupdates)接收更新，需要能访问 Telegram 和选定的模型服务，无需开放入站端口。每个机器人令牌只运行一个实例，并使用独立数据库。

## 1. 准备 Telegram 机器人

向 [@BotFather](https://t.me/BotFather) 发送 `/newbot`，按提示创建机器人，妥善保存令牌。将机器人加入测试群并设为管理员。Telegram 要求机器人具备管理员身份才能收到[成员状态更新](https://core.telegram.org/bots/api#update)。管理员机器人可以保持[隐私模式](https://core.telegram.org/bots/faq#what-messages-will-my-bot-get)开启，仍能收到群消息。

| 用途 | 所需权限 |
| --- | --- |
| 仅检测资料和消息并记录结果 | 管理员身份 |
| 从入群申请补充个人简介 | 邀请用户，可选 |
| 删除命中的消息 | 删除消息 |
| 封禁命中的成员 | 封禁用户 |

用普通成员账号测试。将机器人提升为管理员不会触发对已有成员的检测。入群审批仍交给群管理员处理。

## 2. 配置环境变量

从[配置模板](../../.env.example)创建私有配置文件。以下命令会保留已有的 `.env`。

```sh
test -f .env || cp .env.example .env
chmod 600 .env
```

编辑 `.env`，把占位符换成实际值。模板选用 Perplexity 托管的 Flash 4B 模型。其他服务和旧配置的升级方式见[模型接入](providers.md)。

```dotenv
TELEGRAM_BOT_TOKEN=YOUR_BOTFATHER_TOKEN
DECISION_PROVIDER=perplexity
DECISION_API_KEY=YOUR_PERPLEXITY_KEY
SPAM_ACTION=log
PROFILE_ACTION=log
```

**群组白名单留空时，机器人会处理它加入的所有群。** 如果不知道群 ID，先让机器人只加入一个测试群。启动后邀请测试账号入群，从检测日志的 `chat=` 后读取带负号的数字。将它填入 `ALLOWED_CHAT_IDS`，再把机器人加入其他群。仅记录模式仍会将检测内容发给模型服务。

| 变量 | 默认值或要求 | 用途 |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | 运行机器人时必填 | BotFather 提供的令牌。单独评测模型时无需填写。 |
| `DECISION_PROVIDER` | 模板选用 `perplexity` | 省略此变量时继续使用 `systemone`（Jev），避免旧密钥发往其他服务。 |
| `DECISION_API_KEY` | 托管服务必填 | 直接填密钥，不加 Bearer 前缀。允许匿名访问的本地服务可留空。 |
| `DECISION_URL` | 由服务决定 | 包含推理路径的完整 HTTP(S) 地址。部分服务需填写专属地址。 |
| `DECISION_MODEL` | 由服务决定 | 模型 ID、部署名或网关路由名。 |
| `ALLOWED_CHAT_IDS` | 空 | 多个数字 ID 用英文逗号分隔，如 `-1001234567890,-987654321`。保留负号。 |
| `SPAM_ACTION` | `log` | 消息处理模式，可选 `log`、`delete`、`ban`。 |
| `PROFILE_ACTION` | `SPAM_ACTION=ban` 时为 `ban`，其他情况为 `log` | 可单独指定 `log` 或 `ban`。**资料命中时可在首次发言前封禁成员。** 详见[检测规则](screening.md)。 |
| `SPAM_THRESHOLD` | [自动选择](screening.md) | 可选。设置消息阈值，大于 0 且不超过 1。两项资料配置都省略时也用于入群资料。 |
| `PROFILE_THRESHOLD` | 设置 `PROFILE_ACTION` 后自动选择 | 单独覆盖入群资料的阈值，取值范围同上。 |
| `DATABASE_PATH` | `data/antispam.sqlite3` | 相对于运行目录的数据库路径，程序会创建缺失的父目录。 |

## 3. 选择一种启动方式

### Docker Compose

安装 Docker 和 Compose v2 或更新版本。Compose 会读取 `.env` 和项目的[服务配置](../../compose.yaml)。

```sh
docker compose config --quiet
docker compose up -d --build
docker compose logs -f bot
```

容器以 UID 10001 运行，根文件系统只读。名为 `state` 的数据卷挂载到 `/app/data`，数据库应放在这个目录内。按 Ctrl+C 只会退出日志查看，机器人继续运行。

修改 `.env` 后运行 `docker compose up -d --force-recreate bot`。如果还改了代码，增加 `--build`。用 `docker compose down` 停止服务并保留数据卷。

### 本机 Python

使用带 SQLite 的 Python 3.11 或更新版本，无需安装第三方运行依赖。Python 直接读取进程环境变量。以下命令会在 Bash 或兼容 POSIX 的终端执行 `.env` 中的内容，请只加载自己信任且符合 shell 语法的配置文件。

```sh
python3 -c 'import sqlite3, sys; print(sys.version, sqlite3.sqlite_version)'
set -a
. ./.env
set +a
python3 -m antispam
```

按 Ctrl+C 停止机器人。修改配置后建议打开新终端，再执行上述命令，避免已删除的设置仍留在环境变量里。

## 4. 验证前五条消息

用新的普通成员账号入群，连续发送六条短消息。下面是使用虚构 ID 和分数的日志片段。

```text
INFO Starting provider=perplexity model=pplx-decider-flash-v1.3 join_threshold=0.9 message_threshold=0.5 profile_action=log action=log
INFO Review chat=-1001234567890 user=42 stage=join number=0 message=None probability=0.01000 spam=False threshold=0.9
INFO Review chat=-1001234567890 user=42 stage=message number=1 message=21 probability=0.02000 spam=False threshold=0.5
```

预期有一条入群检测记录，之后依次出现第 1 至第 5 条消息的记录。第 6 条不再产生检测记录。仅看到启动日志还不能确认两个接口的凭据均有效。若缺少检测记录，请查看[运维与排错](operations.md)。启用自动处理前，建议先用本群样本[评测阈值](evaluation.md)。

---

[模型接入](providers.md) · [检测规则与隐私](screening.md) · [模型评测](evaluation.md) · [运维与排错](operations.md)
