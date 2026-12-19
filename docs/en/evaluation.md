# Model evaluation

[Home](../../README.md) · [简体中文](../zh-CN/evaluation.md)

The [evaluation command](../../antispam/evaluate.py) has two independent steps. **`predict` sends samples to the configured provider** and may incur charges. **`report` works offline** on saved predictions. Neither step starts the bot, requires a Telegram token or takes moderation actions.

## Try two thresholds without an API key

Run these commands from the project root with Python 3.11+. The [four synthetic predictions](../examples/predictions.jsonl) illustrate the calculation. They are not measurements of any provider.

```sh
python3 -m antispam.evaluate report docs/examples/predictions.jsonl --threshold 0.98 --price-per-million 0.10
python3 -m antispam.evaluate report docs/examples/predictions.jsonl --threshold 0.95
```

| Threshold | Legitimate examples flagged | Spam examples missed |
| --- | --- | --- |
| 0.98 | 0 of 2 | 1 of 2 |
| 0.95 | 1 of 2 | 0 of 2 |

Lowering the threshold catches the spam example scored 0.96. It also flags the legitimate example scored 0.97. If the bot could ban users, review the false positives individually before deciding whether the extra detection is worth it.

Both runs report 95 ms median latency and 1,000 input tokens. At the illustrative price of 0.10 per million tokens, the first run reports an estimated cost of 0.0001 in the same currency. The second run omits the price, so its cost is `null`.

## Score a provider

Choose a [provider](providers.md) in `.env`. The [eight included samples](../../examples/reviews.jsonl) cover profile checks, ordinary messages, a split promotion, a scam warning and instructions embedded in spam. Use them to verify the integration. The set is too small to establish a production threshold.

Run **one** of the following sets of commands. They write `scores-a.jsonl` on the host. Choose a new filename for each run because shell redirection replaces an existing file.

### Python

Use a fresh shell and a trusted, shell-compatible `.env` file.

```sh
set -a
. ./.env
set +a
python3 -m antispam.evaluate predict examples/reviews.jsonl > scores-a.jsonl
wc -l scores-a.jsonl
python3 -m antispam.evaluate report scores-a.jsonl
```

### Docker Compose

The image includes the eight input samples. The report command mounts the saved predictions read-only.

```sh
docker compose build bot
docker compose run --rm -T bot python -m antispam.evaluate predict examples/reviews.jsonl > scores-a.jsonl
wc -l scores-a.jsonl
docker compose run --rm -T -v "$PWD/scores-a.jsonl:/app/scores.jsonl:ro" bot python -m antispam.evaluate report scores.jsonl
```

A successful run produces eight lines. A failed prediction stops the command and identifies the example number. Check the exit status and line count before comparing runs. A truncated output file can still yield a plausible report.

## Check profile ads separately

The [16 synthetic profiles](../../examples/profiles.jsonl) pair eight ads with eight controls. They cover ads in either part of a name, offers split across the display name, promotional usernames and bios. Controls include a designer, an industry researcher and a scam warning.

With the provider environment loaded, score the file once and compare the Flash logging and banning cutoffs offline.

```sh
python3 -m antispam.evaluate predict examples/profiles.jsonl > scores-profiles.jsonl
wc -l scores-profiles.jsonl
python3 -m antispam.evaluate report scores-profiles.jsonl --threshold 0.90
python3 -m antispam.evaluate report scores-profiles.jsonl --threshold 0.95
python3 -m antispam.evaluate report scores-profiles.jsonl --threshold 0.98
```

For Compose, substitute the profile input and output paths in the Docker commands above. Expect 16 lines.

In one local BF16 run with `pplx-decider-flash-v1.3`, the three cutoffs detected 8, 6 and 3 of the 8 ads respectively. None flagged any of the 8 controls. At 0.95 the two misses were short offers in the first or last name. Review the errors on your provider and group before enabling bans. The synthetic cases overlap with prompt development and cannot establish a production error rate.

## Prepare your own cases

Use UTF-8 JSON Lines with one review per nonempty line. `spam` must be a boolean label. Only the `state` object is sent to the model.

```jsonl
{"spam":false,"state":{"stage":"join","profile":{"first_name":"Sam","last_name":null,"username":null,"bio":"Trail running","avatar":null}}}
```

For a message review, use the [message state example](screening.md) as `state`. Label the newest message. Include any previous messages explicitly, since the tool evaluates each line independently. Remove identifying data and private links before sending samples to a remote provider.

Keep the same labeled input and order when comparing providers. Record the provider, model ID and date alongside each run. Predictions store the review stage, labels, probabilities, the effective threshold, elapsed milliseconds and available input token counts. They omit sample text and model IDs. Review the original line at the same position to investigate an error.

## Read the report

| Field | Interpretation |
| --- | --- |
| `examples` | Number of scored reviews, not the number of unique users. |
| `threshold`, `threshold_counts` | The shared cutoff or `null` for mixed cutoffs, and the number of reviews at each cutoff. |
| `precision`, `recall` | Share of flagged examples labeled spam, and share of labeled spam detected. A zero denominator gives `null`. |
| `false_positives`, `false_positive_rate` | Legitimate reviews at or above the threshold, and their share of all legitimate reviews. |
| `false_negatives`, `false_negative_rate` | Spam reviews below the threshold, and their share of all spam reviews. |
| `median_latency_ms` | Median elapsed time per prediction, including client retries. |
| `input_tokens`, `estimated_cost` | Reported input total and its cost at `--price-per-million`. Caching, failed attempts and extra fees are excluded. |

A rate is `null` if the input contains no examples of that class. Missing usage on any line makes both the token total and cost `null`.

For new samples, keep the profile in `join` rows only. The adapters discard a legacy `profile` field from message rows. Test name-only and username-only ads alongside job titles and scam warnings.

A command-line `--threshold` sets one cutoff for every row. Otherwise, `PROFILE_THRESHOLD` applies to rows marked `stage=join`. `SPAM_THRESHOLD` applies to messages and legacy rows with no stage, and also to profiles if both profile settings are omitted. Rows without an override use their saved cutoff or 0.98 if missing. Changing an action does not recalculate saved cutoffs. See [screening](screening.md) before changing actions.

---

[Setup and configuration](setup.md) · [Decision providers](providers.md) · [Screening and privacy](screening.md) · [Operations and troubleshooting](operations.md)
