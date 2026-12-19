# Decision providers

[Home](../../README.md) · [简体中文](../zh-CN/providers.md)

Choose **one** block below. Replace the provider settings in `.env` and keep the Telegram and moderation settings. The [adapters](../../antispam/providers.py) use separate profile and message questions. No sample is forwarded to a second provider if the first one fails.

1. Remove old `DECISION_URL` and `DECISION_MODEL` overrides. A leftover URL can direct the new key and content to the wrong server. A custom URL must include the complete inference path. Use HTTPS for remote endpoints.
2. Replace the uppercase placeholders. Supply a raw key without the Bearer prefix. Most adapters add that prefix automatically. Gemini and Microsoft use their own headers.
3. Run the [sample evaluation](evaluation.md) with the new configuration. Restart the bot with both `SPAM_ACTION=log` and `PROFILE_ACTION=log` as described in [setup](setup.md). Review the new scores before enabling deletion or bans.

**Docker networking.** Inside the container, `127.0.0.1` points to the bot container. For a separate inference server, replace the loopback address in the examples with a service name or host address reachable from the container.

## [TypeSafe Jev](https://docs.typesafe.ai/models)

```dotenv
DECISION_PROVIDER=systemone
DECISION_API_KEY=YOUR_TYPESAFE_KEY
```

The default endpoint is `https://api.typesafe.ai/v1/systemone` and the pinned model is `jev-1.16.0`. The `typesafe` preset uses the same defaults. Older configurations without `DECISION_PROVIDER` use `systemone`.

## [Perplexity Decider](https://docs.perplexity.ai/docs/decisions/decisions)

```dotenv
DECISION_PROVIDER=perplexity
DECISION_API_KEY=YOUR_PERPLEXITY_KEY
```

The preset uses `pplx-decider-flash-v1.3` (4B) at `https://api.perplexity.ai/v1/decisions` with System One questions. It calls Perplexity's hosted API. The bot image contains no model weights.

**Upgrading an existing Perplexity installation** changes the model to Flash if you left `DECISION_MODEL` unset. To keep the previous 27B model, set `DECISION_MODEL=pplx-decider-v1.3` before upgrading. To try Flash, set `SPAM_ACTION=log` and `PROFILE_ACTION=log` and check the startup log. An old `SPAM_THRESHOLD=0.98` still overrides the [automatic message cutoff](screening.md). Clear both threshold overrides and restart to use automatic cutoffs.

## [OpenAI Decisions](https://developers.openai.com/api/docs/guides/decisions)

```dotenv
DECISION_PROVIDER=openai
DECISION_API_KEY=YOUR_OPENAI_KEY
```

The preset calls `https://api.openai.com/v1/decisions` with `gpt-6-luna`. It sends evidence as a user `input_json` part. The bot requires one `predicate` answer named `spam` and reads its `probability`. A refusal skips enforcement.

## [Google Gemini Decisions](https://aistudio.google.com/docs/decisions-api)

```dotenv
DECISION_PROVIDER=gemini
DECISION_API_KEY=YOUR_GEMINI_KEY
```

The preset uses `gemini-decision-2` at `https://generativelanguage.googleapis.com/v1beta/decisions`. It sends the key in `x-goog-api-key`, serializes the evidence as `input` and translates the criteria to `true_description` and `false_description`. The bot uses `noul` for the spam probability. For example, `noul=0.01` and `confidence=0.99` give a spam probability of 1%.

## [Doubao · Volcengine Ark](https://docs.volcengine.com/docs/ark/decision-model?lang=zh)

```dotenv
DECISION_PROVIDER=doubao
DECISION_API_KEY=YOUR_ARK_KEY
DECISION_MODEL=doubao-seed-2-1-lite-260915
```

The Beijing endpoint is `https://ark.cn-beijing.volces.com/api/v1/systemone`. The bot adds `ark-beta-systemone-api: true`. If you use a deployed Ark inference endpoint, put its ID in `DECISION_MODEL`.

## [Alibaba Cloud Model Studio](https://help.aliyun.com/zh/model-studio/decision-model-api)

```dotenv
DECISION_PROVIDER=bailian
DECISION_API_KEY=YOUR_DASHSCOPE_KEY
DECISION_URL=https://WORKSPACE_ID.cn-beijing.maas.aliyuncs.com/compatible-mode/v1/systemone
```

Replace `WORKSPACE_ID` and the region with values for your workspace. The key must match that region. The default model is `decision-model`. Keep the entire `/compatible-mode/v1/systemone` path.

## [Microsoft Foundry](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/how-to/use-foundry-models-microsoft-decision)

```dotenv
DECISION_PROVIDER=microsoft
DECISION_API_KEY=YOUR_FOUNDRY_KEY
DECISION_URL=https://RESOURCE.services.ai.azure.com/providers/microsoft/v1/systemone
DECISION_MODEL=YOUR_DEPLOYMENT_NAME
```

Copy the resource endpoint from your Microsoft-Decision-1.1 deployment, append `/providers/microsoft/v1/systemone` once, and use the **deployment name** for the model. This preset uses the `api-key` header.

## [Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/models/clef-2/)

```dotenv
DECISION_PROVIDER=cloudflare
DECISION_API_KEY=YOUR_WORKERS_AI_TOKEN
DECISION_URL=https://api.cloudflare.com/client/v4/accounts/ACCOUNT_ID/ai/run/@cf/cloudflare/clef-2
```

Replace `ACCOUNT_ID`. The full model path in the URL corresponds to the short `DECISION_MODEL=clef-2` selector in the body. The client checks `success` and extracts the answer from `result` in the [REST response](https://developers.cloudflare.com/workers-ai/get-started/rest-api/).

## [Tencent Cloud CMR](https://cloud.tencent.com/document/product/1829/139684)

```dotenv
DECISION_PROVIDER=tencent
DECISION_API_KEY=YOUR_CMR_KEY
DECISION_URL=https://CMR_HOST/v1/decisions
DECISION_MODEL=YOUR_ROUTE_NAME
```

CMR routes requests to an upstream model. Use the instance URL, CMR key and logical model name from your console. Choose a route that returns `answers.spam.type` as `noul` and a numeric `answers.spam.noul`.

## [Strands Decider](https://github.com/strands-labs/strands-decider/blob/main/docs/inference.md)

```dotenv
DECISION_PROVIDER=strands
DECISION_API_KEY=
DECISION_URL=http://127.0.0.1:8000/v1/systemone
```

Start `strands-decider serve` separately with your chosen checkpoint. The server selects the model at startup. This adapter sends the serialized state and the question without a model field. The bot image does not contain model weights.

## [Custom System One server](https://api.typesafe.ai/openapi.json)

```dotenv
DECISION_PROVIDER=systemone
DECISION_API_KEY=
DECISION_URL=http://127.0.0.1:9000/v1/systemone
DECISION_MODEL=YOUR_LOCAL_MODEL
```

Supply the actual URL and model ID. The server must accept a JSON POST with `model`, a structured `state` and `questions.spam`. An empty key omits the Authorization header. A valid response can look like the example below.

```json
{"answers":{"spam":{"type":"noul","noul":0.04}}}
```

All adapters require a numeric probability in the inclusive range 0 to 1. A boolean, a string or a confidence value by itself is insufficient. [Troubleshoot invalid responses](operations.md) before changing the threshold.

---

[Setup and configuration](setup.md) · [Screening and privacy](screening.md) · [Model evaluation](evaluation.md) · [Operations and troubleshooting](operations.md)
