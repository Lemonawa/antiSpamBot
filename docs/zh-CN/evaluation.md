# 模型评测

[首页](../../README.zh-CN.md) · [English](../en/evaluation.md)

[评测命令](../../antispam/evaluate.py)分为两个独立步骤。**`predict` 会将样本发送给配置的模型服务**，可能产生费用。**`report` 使用已保存的预测结果离线计算指标**。两步都不需要 Telegram 令牌，不会启动机器人，也不会操作群成员。

## 不用密钥，先试两个阈值

在项目根目录使用 Python 3.11 或更新版本运行以下命令。[四条模拟预测结果](../examples/predictions.jsonl)只用于演示计算过程，不代表任何服务商的实测表现。

```sh
python3 -m antispam.evaluate report docs/examples/predictions.jsonl --threshold 0.98 --price-per-million 0.10
python3 -m antispam.evaluate report docs/examples/predictions.jsonl --threshold 0.95
```

| 阈值 | 正常样本被误判 | 垃圾样本被漏掉 |
| --- | --- | --- |
| 0.98 | 2 条中有 0 条 | 2 条中有 1 条 |
| 0.95 | 2 条中有 1 条 | 2 条中有 0 条 |

调低阈值后，得分 0.96 的垃圾样本被识别出来，得分 0.97 的正常样本也被误判。如果打算启用封禁，请先逐条检查误报，衡量多拦下一条广告是否值得承担误封风险。

两次报告的延迟中位数均为 95 毫秒，输入总量为 1,000 Token。第一条命令假设每百万 Token 价格为 0.10，估算成本为同一货币单位的 0.0001。第二条命令没有提供价格，成本字段显示 `null`。

## 用真实模型预测

先在 `.env` 中[选择模型服务](providers.md)。项目附带的[八条样本](../../examples/reviews.jsonl)覆盖入群资料、正常聊天、分开发送的推广、反诈提醒和夹带指令的广告。它们适合验证接口是否接通，样本量不足以确定正式群组的处罚阈值。

以下两种方式**任选一种**，结果都写入主机上的 `scores-a.jsonl`。命令中的重定向会覆盖同名文件，比较不同模型时请换用不同文件名。

### Python

打开新终端，确认 `.env` 来源可信且符合 shell 语法。

```sh
set -a
. ./.env
set +a
python3 -m antispam.evaluate predict examples/reviews.jsonl > scores-a.jsonl
wc -l scores-a.jsonl
python3 -m antispam.evaluate report scores-a.jsonl
```

### Docker Compose

镜像中已经包含八条输入样本。生成报告时，命令会将主机上的预测结果以只读方式挂载到容器内。

```sh
docker compose build bot
docker compose run --rm -T bot python -m antispam.evaluate predict examples/reviews.jsonl > scores-a.jsonl
wc -l scores-a.jsonl
docker compose run --rm -T -v "$PWD/scores-a.jsonl:/app/scores.jsonl:ro" bot python -m antispam.evaluate report scores.jsonl
```

成功执行后应有八行结果。若某个样本调用失败，预测会停止并提示样本序号。比较之前请核对退出状态和行数。即使结果文件不完整，也可能生成一份看起来正常的报告。

## 单独评测资料广告

[16 份合成资料](../../examples/profiles.jsonl)包含 8 份广告和 8 份正常对照。广告分别出现在名、姓、拼接后的昵称、用户名和简介中。对照包括广告设计师、行业研究员和反诈提醒。

加载模型服务的环境变量后，只需预测一次，就能离线比较 Flash 的记录阈值与封禁阈值。

```sh
python3 -m antispam.evaluate predict examples/profiles.jsonl > scores-profiles.jsonl
wc -l scores-profiles.jsonl
python3 -m antispam.evaluate report scores-profiles.jsonl --threshold 0.90
python3 -m antispam.evaluate report scores-profiles.jsonl --threshold 0.95
python3 -m antispam.evaluate report scores-profiles.jsonl --threshold 0.98
```

使用 Compose 时，替换上方 Docker 命令中的输入和输出路径即可。结果应有 16 行。

本地用 BF16 版 `pplx-decider-flash-v1.3` 实测一次，以上三个阈值分别检出 8、6、3 份广告，8 份正常资料均未误判。0.95 下漏掉的两份都是名或姓里的短广告。部分合成样本也用于调整提示词，无法据此估计实际群组的误判率。开启封禁前，请用自己的模型服务和群组样本检查误判与漏判。

## 准备自己的样本

使用 UTF-8 编码的 JSON Lines 文件，每个非空行代表一次检测。`spam` 必须是布尔值标签。只有 `state` 对象会发给模型。

```jsonl
{"spam":false,"state":{"stage":"join","profile":{"first_name":"Sam","last_name":null,"username":null,"bio":"Trail running","avatar":null}}}
```

检测消息时，可将[消息检测示例](screening.md)作为 `state`，标签对应最新一条消息。各行独立评测，需要的历史消息请直接放进该行。发送给远程服务前，先移除可识别个人身份的信息和私密链接。

横向比较时，各模型使用同一份标注样本并保持顺序一致。建议另外记录服务商、模型 ID 和日期。结果文件保存检测阶段、标签、概率、实际阈值、耗时和可用的输入 Token 数，不包含样本正文或模型 ID。排查误判时，按顺序回到原始输入中查找对应样本。

## 解读报告

| 字段 | 含义 |
| --- | --- |
| `examples` | 完成检测的样本数，同一用户可以有多条样本。 |
| `threshold`、`threshold_counts` | 统一阈值和各阈值对应的样本数。使用多个阈值时，`threshold` 为 `null`。 |
| `precision`、`recall` | 命中样本中标为垃圾信息的比例，以及标为垃圾信息的样本中被检出的比例。分母为零时返回 `null`。 |
| `false_positives`、`false_positive_rate` | 分数大于或等于阈值的正常样本数，以及它们占全部正常样本的比例。 |
| `false_negatives`、`false_negative_rate` | 分数低于阈值的垃圾样本数，以及它们占全部垃圾样本的比例。 |
| `median_latency_ms` | 单次预测耗时的中位数，包含客户端重试时间，单位为毫秒。 |
| `input_tokens`、`estimated_cost` | 接口返回的输入总量，以及根据 `--price-per-million` 估算的费用。未计入缓存差价、失败尝试和其他费用。 |

缺少某一类样本时，对应比率为 `null`。任意一条缺少用量数据时，输入总量和估算费用都为 `null`。

新样本只需在 `join` 行提供个人资料。适配器会丢弃旧消息样本中的 `profile` 字段。建议同时测试仅昵称或用户名带广告的资料，以及正常职业描述和反诈提醒。

命令行 `--threshold` 会对所有记录使用同一个阈值。省略该参数时，`PROFILE_THRESHOLD` 用于标有 `stage=join` 的记录，`SPAM_THRESHOLD` 用于消息和没有阶段标记的旧记录。两项资料配置都省略时，`SPAM_THRESHOLD` 也用于资料。没有覆盖项时使用每条预测保存的阈值，缺失时采用 0.98。只改处理模式不会重新计算已保存的阈值。切换操作前，请先看[检测规则](screening.md)。

---

[部署与配置](setup.md) · [模型接入](providers.md) · [检测规则与隐私](screening.md) · [运维与排错](operations.md)
