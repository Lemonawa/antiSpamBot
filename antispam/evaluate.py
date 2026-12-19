"""Score labeled examples with one provider or evaluate saved predictions offline."""

import argparse
import json
import math
import os
import statistics
import time
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path

from .api import ApiError, Decision
from .config import DEFAULT_THRESHOLD, Config, threshold_from_env


def predict(records: Iterable[dict], client: Decision) -> Iterator[dict]:
    for index, record in enumerate(records, 1):
        state = record.get("state")
        if not isinstance(state, dict) or state.get("stage") not in {"join", "message"}:
            raise ValueError(f"Invalid state in example {index}")
        start = time.monotonic()
        try:
            probability, tokens = client.predict(state)
        except ApiError as error:
            raise ValueError(f"Provider failed on example {index}: {error}") from None
        yield {
            "stage": state["stage"],
            "spam": record["spam"],
            "probability": probability,
            "threshold": client.config.threshold_for(state["stage"]),
            "latency_ms": round((time.monotonic() - start) * 1000, 2),
            "input_tokens": tokens,
        }


def report(
    records: Iterable[dict],
    threshold: float | None = None,
    price: float | None = None,
    *,
    profile_threshold: float | None = None,
    message_threshold: float | None = None,
) -> dict:
    for value in (threshold, profile_threshold, message_threshold):
        if value is not None and not 0 < value <= 1:
            raise ValueError("Threshold must be greater than 0 and at most 1")
    if price is not None and (not math.isfinite(price) or price < 0):
        raise ValueError("Price must be a nonnegative finite number")
    positives = false_positives = false_negatives = 0
    thresholds = Counter()
    times = []
    tokens = []
    for index, row in enumerate(records, 1):
        probability = row.get("probability")
        ms = row.get("latency_ms")
        if type(probability) not in (float, int) or not 0 <= probability <= 1:
            raise ValueError(f"Invalid probability in prediction {index}")
        if type(ms) not in (float, int) or not math.isfinite(ms) or ms < 0:
            raise ValueError(f"Invalid latency in prediction {index}")
        cutoff = threshold
        if cutoff is None:
            cutoff = profile_threshold if row.get("stage") == "join" else message_threshold
        if cutoff is None:
            cutoff = row.get("threshold", DEFAULT_THRESHOLD)
        if type(cutoff) not in (float, int) or not 0 < cutoff <= 1:
            raise ValueError(f"Invalid threshold in prediction {index}")
        thresholds[float(cutoff)] += 1
        times.append(ms)
        count = row.get("input_tokens")
        if type(count) is int and count >= 0:
            tokens.append(count)
        if row["spam"]:
            positives += 1
            false_negatives += probability < cutoff
        else:
            false_positives += probability >= cutoff
    if not times:
        raise ValueError("No predictions to evaluate")
    negatives = len(times) - positives
    true_positives = positives - false_negatives
    flagged = true_positives + false_positives
    total = sum(tokens) if len(tokens) == len(times) else None
    return {
        "examples": len(times),
        "threshold": next(iter(thresholds)) if len(thresholds) == 1 else None,
        "threshold_counts": {str(value): count for value, count in thresholds.items()},
        "precision": true_positives / flagged if flagged else None,
        "recall": true_positives / positives if positives else None,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "false_positive_rate": false_positives / negatives if negatives else None,
        "false_negative_rate": false_negatives / positives if positives else None,
        "median_latency_ms": statistics.median(times),
        "input_tokens": total,
        "estimated_cost": total * price / 1_000_000
        if total is not None and price is not None
        else None,
    }


def rows(path: Path) -> Iterator[dict]:
    with path.open(encoding="utf-8") as source:
        for index, line in enumerate(source, 1):
            if not line.strip():
                continue
            record = json.loads(line)
            if not isinstance(record, dict) or type(record.get("spam")) is not bool:
                raise ValueError(f"Expected a boolean spam label on line {index}")
            yield record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    score = commands.add_parser("predict", help="Send examples to the configured provider")
    score.add_argument("file", type=Path)
    summarize = commands.add_parser("report", help="Analyze predictions without network access")
    summarize.add_argument("file", type=Path)
    summarize.add_argument(
        "--threshold",
        type=float,
        help="Use a single threshold for all reviews, overriding environment and saved cutoffs",
    )
    summarize.add_argument("--price-per-million", type=float, help="Price per million input tokens")
    args = parser.parse_args()
    try:
        if args.command == "predict":
            client = Decision(Config.from_env(os.environ, require_telegram=False))
            for row in predict(rows(args.file), client):
                print(json.dumps(row), flush=True)
        else:
            message_threshold = profile_threshold = None
            if args.threshold is None:
                message_threshold = threshold_from_env(os.environ, "SPAM_THRESHOLD")
                profile_threshold = threshold_from_env(os.environ, "PROFILE_THRESHOLD")
                if profile_threshold is None and "PROFILE_ACTION" not in os.environ:
                    profile_threshold = message_threshold
            metrics = report(
                rows(args.file),
                args.threshold,
                args.price_per_million,
                profile_threshold=profile_threshold,
                message_threshold=message_threshold,
            )
            print(json.dumps(metrics, indent=2))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
