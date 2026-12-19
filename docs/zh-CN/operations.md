# 运维与排错

[首页](../../README.zh-CN.md) · [English](../en/operations.md)

排查时先确认机器人收到了 Telegram 更新，再确认模型返回了有效结果，最后检查机器人能否执行群管理操作。按这个顺序检查，可以区分没收到消息、分数没到阈值和删消息失败。

## 查看服务状态

```sh
docker compose ps
docker compose logs --tail 100 bot
```

使用本机 Python 时，直接查看运行机器人的终端。按下面的顺序定位日志。

| 日志片段 | 可以确认的情况 |
| --- | --- |
| `Starting provider=… model=… join_threshold=… message_threshold=… profile_action=… action=…` | 程序已打开数据库。每次部署后请核对模型、资料和消息的阈值以及处理模式。 |
| `Review … stage=join number=0` | 机器人收到了入群通知，模型也返回了有效概率。 |
| `Review … stage=message number=…` | 这条消息占用了一个名额，模型给出了结果。序号按群和成员分别计算。 |
| `spam=True` | 分数达到阈值。仅记录模式到此为止。 |
| `Moderated … action=…` | Telegram 管理操作成功。 |
| `Skipping moderation after membership change` | 执行操作前，对方已离群或成为管理员、群主。 |

日志包含群 ID、用户 ID 和消息 ID，不记录消息正文、简介和密钥。对外分享日志前请隐去这些标识。验证 Compose 配置时使用 `docker compose config --quiet`，避免将解析后的密钥打印到终端。

## 常见问题

| 现象 | 优先检查 |
| --- | --- |
| 启动即出现 `Configuration error` | 核对[变量名和取值范围](setup.md)。按服务要求填写完整接口地址、部署名或路由名。清理之前的覆盖项并重新加载环境变量。 |
| `Telegram rejected the bot token` | 核对 `TELEGRAM_BOT_TOKEN` 中的 BotFather 令牌。模型密钥应填在 `DECISION_API_KEY`。 |
| `Polling conflict` | 停掉使用同一令牌的其他轮询进程，检查是否已有 [Webhook](https://core.telegram.org/bots/api#getwebhookinfo)。机器人不会自动移除它。变更前先确认原有服务的交接安排。 |
| 没有入群检测记录 | 核对管理员身份、群 ID 的负号和白名单。用普通账号实际入群测试。仅提交入群申请或让已有成员发言都不会启动检测。 |
| 入群检测正常，但没有消息记录 | 检查是否已发满五条、匿名发言、编辑旧消息、已被封禁或升为管理员。用同一账号在同一群发送一条新的纯文字消息。 |
| 缺少简介或头像 | Telegram 可能不返回简介。若想使用申请中的简介，请检查可选的邀请用户权限。当前版本的头像字段始终为空。 |
| `Decision unavailable` 并出现 HTTP 401、403 或 404 | 检查模型密钥、工作区、区域、接口路径和模型访问权限。可以单独[用模拟样本调用模型](evaluation.md)，排除 Telegram 的影响。 |
| `Invalid spam probability from Decision` | 检查接口是否符合选定的[服务格式](providers.md)。拒答或格式异常时跳过处罚。普通聊天补全接口无法提供预期的决策字段。 |
| `Moderation failed` | 核对删除消息或封禁用户权限。删除失败时还要检查 [Telegram 的删除限制](https://core.telegram.org/bots/api#deletemessage)。若资料命中未封禁，请单独核对 `PROFILE_ACTION`。 |
| SQLite 无法打开或写入 | 检查挂载目录、磁盘剩余空间和权限。容器使用 UID 10001，还需要在目录中创建 SQLite 日志文件。 |

## 恢复与重试

- 机器人按顺序处理更新。Telegram 长轮询最多等待 30 秒。安静的群可能很久没有新日志，模型响应慢也会延迟后续检测。
- 长轮询遇到 HTTP 401、404、409 以外的错误时，依次等待 1、2、4、8、16 秒，之后每次等待 30 秒。若服务端要求等待更久，以服务端为准。成功轮询一次后重置等待时间。
- 网络传输错误、HTTP 408、429 或服务端错误发生时，若指定的等待时间不超过两秒，模型客户端会重试一次，至少等待半秒。失败的消息检测仍占前五条的名额。删除和封禁失败后不会自动重试。
- SQLite 把更新进度和成员状态一起提交。如果外部请求已成功但程序在提交前崩溃，重启后可能重复该请求。连续六天没有保存新更新时，机器人从偏移量零开始轮询，以适应 Telegram 的[更新 ID 规则](https://core.telegram.org/bots/api#update)。这不会拉取群聊天历史。
- 普通群升级为超级群时，机器人收到迁移事件后会转移进度。请将新群 ID 加入 `ALLOWED_CHAT_IDS`。白名单检查先于迁移处理，不在范围内的群消息会被忽略。

## 备份和恢复 SQLite

Compose 将数据库保存在名为 `state` 的数据卷。运行 `docker compose down` [停止服务](https://docs.docker.com/reference/cli/docker/compose/down/)会保留该卷。需要保留进度时，请勿使用删除数据卷的选项。

以下命令通过 [SQLite 备份接口](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup)在原数据库旁创建一份名称唯一的一致性副本，检查后打印路径。请在 Compose 机器人运行期间执行，并确保磁盘能容纳另一份数据库。本机 Python 用户先加载与机器人相同的环境变量，再把首行中的 `docker compose exec -T bot python -` 换成 `python3 -`。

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

将打印出的文件复制到数据卷外受保护的存储中。Compose 用户可用 `docker compose cp bot:/app/data/backup-NUMBER.sqlite3 ./`，把文件名换成实际值。备份中可能保留早期的简介和消息摘录，请自行设定保留时间并按期清理副本。

恢复时先停止机器人，将验证过的副本放在持久化目录下的**新可写路径**，另外保留旧数据库及其日志文件。将 `DATABASE_PATH` 改为新路径，以仅记录模式[重新创建服务](https://docs.docker.com/reference/cli/docker/compose/up/)，再验证一次新成员入群。恢复的进度只到备份时为止。

## 运行测试

```sh
python3 -m unittest -v
```

测试使用临时数据库、模拟样本和本机回环 HTTP 服务。无需 Telegram 令牌，也不会产生模型调用费用。运行环境禁止本机套接字时，HTTP 测试会跳过。测试通过后，真实的服务访问权限和 Telegram 权限仍需通过实际部署验证。

---

[部署与配置](setup.md) · [模型接入](providers.md) · [检测规则与隐私](screening.md) · [模型评测](evaluation.md)
