# 模型接入

[首页](../../README.zh-CN.md) · [English](../en/providers.md)

从下面选择**一组**配置，替换 `.env` 中的模型服务设置，保留 Telegram 和群管理设置。所有[适配器](../../antispam/providers.py)分别使用资料和消息两套判断标准。调用失败时，机器人不会把样本转发给其他服务。

1. 先清除旧的 `DECISION_URL` 和 `DECISION_MODEL`。残留的地址可能让新密钥和检测内容发往错误的服务器。自定义地址要包含完整推理路径，远程服务建议使用 HTTPS。
2. 替换大写占位符。直接填写原始密钥，省略 Bearer 前缀。多数适配器会自动添加该前缀，Gemini 和 Microsoft 各自使用专用请求头。
3. 用新配置运行[样本评测](evaluation.md)。按[部署指南](setup.md)重启机器人，先用 `SPAM_ACTION=log` 和 `PROFILE_ACTION=log` 观察分数，再决定是否开启删消息或封禁。

**Docker 网络。** 容器内的 `127.0.0.1` 指向机器人容器自身。模型服务单独运行时，请将下方示例中的回环地址替换为容器可访问的服务名或主机地址。

## [TypeSafe Jev](https://docs.typesafe.ai/models)

```dotenv
DECISION_PROVIDER=systemone
DECISION_API_KEY=YOUR_TYPESAFE_KEY
```

默认地址为 `https://api.typesafe.ai/v1/systemone`，模型固定为 `jev-1.16.0`。`typesafe` 预设采用相同默认值。旧配置没有 `DECISION_PROVIDER` 时仍使用 `systemone`。

## [Perplexity Decider](https://docs.perplexity.ai/docs/decisions/decisions)

```dotenv
DECISION_PROVIDER=perplexity
DECISION_API_KEY=YOUR_PERPLEXITY_KEY
```

预设使用 `pplx-decider-flash-v1.3`（4B），以 System One 格式调用 Perplexity 托管接口 `https://api.perplexity.ai/v1/decisions`。机器人镜像不包含模型权重。

**升级已有的 Perplexity 部署时**，未指定 `DECISION_MODEL` 的配置将切换到 Flash。如需保留原来的 27B 模型，升级前设置 `DECISION_MODEL=pplx-decider-v1.3`。试用 Flash 时，先设置 `SPAM_ACTION=log` 和 `PROFILE_ACTION=log`，检查启动日志。旧配置中的 `SPAM_THRESHOLD=0.98` 仍会覆盖[消息的自动阈值](screening.md)，清除两个阶段的阈值覆盖项并重启即可启用自动阈值。

## [OpenAI Decisions](https://developers.openai.com/api/docs/guides/decisions)

```dotenv
DECISION_PROVIDER=openai
DECISION_API_KEY=YOUR_OPENAI_KEY
```

预设使用 `gpt-6-luna`，调用 `https://api.openai.com/v1/decisions`。机器人将待判断内容放在用户的 `input_json` 中，要求只返回一条名为 `spam` 的 `predicate` 答案，并读取 `probability`。模型拒答时跳过处罚。

## [Google Gemini Decisions](https://aistudio.google.com/docs/decisions-api)

```dotenv
DECISION_PROVIDER=gemini
DECISION_API_KEY=YOUR_GEMINI_KEY
```

预设使用 `gemini-decision-2`，地址为 `https://generativelanguage.googleapis.com/v1beta/decisions`。密钥放在 `x-goog-api-key` 请求头，检测内容序列化后放入 `input`，判断标准映射为 `true_description` 和 `false_description`。机器人读的是 `noul`。例如 `noul=0.01`、`confidence=0.99` 表示垃圾信息概率为 1%。

## [豆包 · 火山方舟](https://docs.volcengine.com/docs/ark/decision-model?lang=zh)

```dotenv
DECISION_PROVIDER=doubao
DECISION_API_KEY=YOUR_ARK_KEY
DECISION_MODEL=doubao-seed-2-1-lite-260915
```

北京区域默认地址为 `https://ark.cn-beijing.volces.com/api/v1/systemone`。机器人自动添加 `ark-beta-systemone-api: true` 请求头。使用火山方舟推理接入点时，把接入点 ID 填入 `DECISION_MODEL`。

## [阿里云百炼](https://help.aliyun.com/zh/model-studio/decision-model-api)

```dotenv
DECISION_PROVIDER=bailian
DECISION_API_KEY=YOUR_DASHSCOPE_KEY
DECISION_URL=https://WORKSPACE_ID.cn-beijing.maas.aliyuncs.com/compatible-mode/v1/systemone
```

替换 `WORKSPACE_ID` 和所在区域，使用同区域的百炼密钥。默认模型为 `decision-model`，注意保留完整的 `/compatible-mode/v1/systemone` 路径。

## [Microsoft Foundry](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/how-to/use-foundry-models-microsoft-decision)

```dotenv
DECISION_PROVIDER=microsoft
DECISION_API_KEY=YOUR_FOUNDRY_KEY
DECISION_URL=https://RESOURCE.services.ai.azure.com/providers/microsoft/v1/systemone
DECISION_MODEL=YOUR_DEPLOYMENT_NAME
```

从 Microsoft-Decision-1.1 部署详情复制资源端点，在末尾加一次 `/providers/microsoft/v1/systemone`。模型字段填写**部署名称**。该预设通过 `api-key` 请求头鉴权。

## [Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/models/clef-2/)

```dotenv
DECISION_PROVIDER=cloudflare
DECISION_API_KEY=YOUR_WORKERS_AI_TOKEN
DECISION_URL=https://api.cloudflare.com/client/v4/accounts/ACCOUNT_ID/ai/run/@cf/cloudflare/clef-2
```

替换 `ACCOUNT_ID`。这里 URL 使用完整模型路径，请求体使用默认短名称 `DECISION_MODEL=clef-2`。机器人先检查 [REST 响应](https://developers.cloudflare.com/workers-ai/get-started/rest-api/)中的 `success`，再读取 `result` 里的答案。

## [腾讯云 CMR](https://cloud.tencent.com/document/product/1829/139684)

```dotenv
DECISION_PROVIDER=tencent
DECISION_API_KEY=YOUR_CMR_KEY
DECISION_URL=https://CMR_HOST/v1/decisions
DECISION_MODEL=YOUR_ROUTE_NAME
```

腾讯云模型路由会将请求转发给上游模型。请填写控制台中的实例地址、CMR 密钥和逻辑模型名。确认该路由返回的 `answers.spam.type` 为 `noul`，且 `answers.spam.noul` 为数字。

## [Strands Decider](https://github.com/strands-labs/strands-decider/blob/main/docs/inference.md)

```dotenv
DECISION_PROVIDER=strands
DECISION_API_KEY=
DECISION_URL=http://127.0.0.1:8000/v1/systemone
```

单独使用 `strands-decider serve` 启动选定的模型。服务端在启动时加载权重，机器人只发送序列化的检测内容和问题，请求中没有模型字段。机器人镜像不包含模型权重。

## [自托管 System One 服务](https://api.typesafe.ai/openapi.json)

```dotenv
DECISION_PROVIDER=systemone
DECISION_API_KEY=
DECISION_URL=http://127.0.0.1:9000/v1/systemone
DECISION_MODEL=YOUR_LOCAL_MODEL
```

填写实际服务地址和模型 ID。服务端需要接受包含 `model`、结构化 `state` 和 `questions.spam` 的 JSON POST 请求。密钥留空时省略 Authorization 请求头。下面是可识别的响应示例。

```json
{"answers":{"spam":{"type":"noul","noul":0.04}}}
```

所有适配器都要求概率为 0 到 1 之间的数字，包含两个端点。布尔值、字符串或单独的置信度都不能用于判定。遇到无效响应时，请先[排查接口](operations.md)，再考虑调整阈值。

---

[部署与配置](setup.md) · [检测规则与隐私](screening.md) · [模型评测](evaluation.md) · [运维与排错](operations.md)
