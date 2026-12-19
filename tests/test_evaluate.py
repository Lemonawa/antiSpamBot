import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from antispam.api import ApiError, Decision
from antispam.config import Config
from antispam.evaluate import main, predict, report

SAMPLES = Path(__file__).parents[1] / "examples/reviews.jsonl"


class EvaluationTests(unittest.TestCase):
    @patch.dict(
        "os.environ", {"DECISION_PROVIDER": "gemini", "DECISION_API_KEY": "test"}, clear=True
    )
    @patch("antispam.api.post_json")
    def test_prediction_and_offline_report_without_telegram(self, post):
        post.return_value = {
            "answers": {"spam": {"type": "noul", "noul": 0.9}},
            "usage": {"total_input_tokens": 100},
        }
        output = io.StringIO()
        with patch("sys.argv", ["evaluate", "predict", str(SAMPLES)]), redirect_stdout(output):
            main()
        self.assertEqual(post.call_count, 8)
        for request in post.call_args_list:
            self.assertNotIn("spam", json.loads(request.args[1]["input"]))
        for line in output.getvalue().splitlines():
            self.assertEqual(
                set(json.loads(line)),
                {"stage", "spam", "probability", "threshold", "latency_ms", "input_tokens"},
            )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "results.jsonl"
            path.write_text(output.getvalue(), encoding="utf-8")
            for threshold, expected in (("0.90", (4, 0)), ("0.91", (0, 4))):
                args = [
                    "evaluate",
                    "report",
                    str(path),
                    "--threshold",
                    threshold,
                    "--price-per-million",
                    "0.1",
                ]
                with patch("sys.argv", args), redirect_stdout(io.StringIO()) as summary:
                    main()
                metrics = json.loads(summary.getvalue())
                self.assertEqual((metrics["false_positives"], metrics["false_negatives"]), expected)
                self.assertEqual(metrics["input_tokens"], 800)
                self.assertAlmostEqual(metrics["estimated_cost"], 0.00008)
        self.assertEqual(post.call_count, 8)

    @patch("antispam.api.post_json")
    def test_report_replays_flash_thresholds_and_allows_a_uniform_override(self, post):
        post.return_value = {"answers": {"spam": {"type": "noul", "noul": 0.50}}}
        client = Decision(Config("", "test", provider="perplexity"))
        rows = list(
            predict(
                [
                    {"spam": False, "state": {"stage": "join"}},
                    {"spam": True, "state": {"stage": "message"}},
                ],
                client,
            )
        )
        metrics = report(rows)
        self.assertIsNone(metrics["threshold"])
        self.assertEqual(metrics["threshold_counts"], {"0.9": 1, "0.5": 1})
        self.assertEqual([row["stage"] for row in rows], ["join", "message"])
        self.assertEqual((metrics["precision"], metrics["recall"]), (1, 1))
        self.assertEqual(report(rows, 0.5)["precision"], 0.5)
        self.assertEqual(report(rows, 0.7)["recall"], 0)
        self.assertIsNone(report(rows, 0.7)["precision"])

    def test_legacy_scores_and_invalid_recorded_thresholds(self):
        row = {"spam": True, "probability": 0.97, "latency_ms": 1}
        self.assertEqual(report([row])["threshold"], 0.98)
        self.assertEqual(report([row])["false_negatives"], 1)
        for value in (None, True, 0, 1.1, "0.5", float("nan")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                report([{**row, "threshold": value}])

    def test_report_cli_threshold_takes_priority_over_environment_and_saved_scores(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "predictions.jsonl"
            row = {"spam": True, "probability": 0.6, "latency_ms": 1, "threshold": 0.5}
            path.write_text(json.dumps(row), encoding="utf-8")
            for env, flags, expected in (
                ({}, [], 0.5),
                ({"SPAM_THRESHOLD": "0.7"}, [], 0.7),
                ({"SPAM_THRESHOLD": "0.7"}, ["--threshold", "0.8"], 0.8),
            ):
                with (
                    self.subTest(env=env, flags=flags),
                    patch.dict("os.environ", env, clear=True),
                    patch("sys.argv", ["evaluate", "report", str(path), *flags]),
                    redirect_stdout(io.StringIO()) as output,
                ):
                    main()
                self.assertEqual(json.loads(output.getvalue())["threshold"], expected)

    def test_missing_usage_is_not_reported_as_free(self):
        rows = [
            {"spam": False, "probability": 0.1, "latency_ms": 20, "input_tokens": 30},
            {"spam": False, "probability": 0.9, "latency_ms": 80, "input_tokens": None},
        ]
        metrics = report(rows, 0.8, 0.01)
        self.assertIsNone(metrics["estimated_cost"])
        self.assertEqual(metrics["false_positive_rate"], 0.5)
        self.assertIsNone(metrics["false_negative_rate"])
        self.assertIsNone(metrics["recall"])
        self.assertEqual(metrics["median_latency_ms"], 50)

    def test_cli_applies_profile_override_only_to_known_join_rows(self):
        row = {"spam": False, "probability": 0.8, "latency_ms": 2}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "predictions.jsonl"
            path.write_text(
                "\n".join(
                    json.dumps({**row, **extra})
                    for extra in ({"stage": "join"}, {"stage": "message"}, {})
                ),
                encoding="utf-8",
            )
            for env, flags, expected in (
                ({}, [], 3),
                ({"PROFILE_THRESHOLD": "0.9"}, [], 2),
                ({"PROFILE_ACTION": "ban"}, [], 2),
                ({"PROFILE_THRESHOLD": "0.9"}, ["--threshold", "0.5"], 3),
            ):
                with (
                    patch.dict("os.environ", {"SPAM_THRESHOLD": "0.6", **env}, clear=True),
                    patch("sys.argv", ["evaluate", "report", str(path), *flags]),
                    redirect_stdout(io.StringIO()) as output,
                ):
                    main()
                self.assertEqual(json.loads(output.getvalue())["false_positives"], expected)

    @patch("antispam.api.post_json")
    def test_provider_failure_cannot_be_scored_as_a_negative(self, post):
        post.side_effect = ApiError("Unauthorized", 401)
        client = Decision(Config("", "test", provider="openai"))
        with self.assertRaisesRegex(ValueError, "example 1"):
            list(predict([{"spam": True, "state": {"stage": "join"}}], client))

    def test_reject_invalid_reports(self):
        row = {"spam": True, "probability": 0.4, "latency_ms": 1}
        for rows, threshold in [([], 0.5), ([row], 1.1), ([{**row, "probability": True}], 0.5)]:
            with self.subTest(rows=rows, threshold=threshold), self.assertRaises(ValueError):
                report(rows, threshold)
