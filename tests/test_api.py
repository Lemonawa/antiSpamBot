import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from antispam.__main__ import poll
from antispam.api import ApiError, Decision, Telegram
from antispam.config import Config


class ConfigurationTests(unittest.TestCase):
    def test_fresh_install_template_uses_flash_in_log_mode(self):
        template = Path(__file__).parents[1] / ".env.example"
        env = dict(
            line.split("=", 1)
            for line in template.read_text(encoding="utf-8").splitlines()
            if line and not line.startswith("#")
        )
        env.update(TELEGRAM_BOT_TOKEN="token", DECISION_API_KEY="key")
        config = Config.from_env(env)
        self.assertEqual(config.provider, "perplexity")
        self.assertEqual(config.model, "pplx-decider-flash-v1.3")
        self.assertEqual(config.action, "log")
        self.assertEqual(config.action_for("join"), "log")
        self.assertEqual(config.threshold_for("join"), 0.90)
        self.assertEqual(config.threshold_for("message"), 0.50)

    def test_defaults_do_not_expose_secrets(self):
        config = Config.from_env(
            {"TELEGRAM_BOT_TOKEN": "hidden-token", "DECISION_API_KEY": "hidden-key"}
        )
        self.assertNotIn("hidden", repr(config))
        self.assertEqual(config.action, "log")
        self.assertEqual(config.model, "jev-1.16.0")
        self.assertEqual(config.threshold_for("message"), 0.98)
        self.assertEqual(config.url, "https://api.typesafe.ai/v1/systemone")

    def test_explicit_threshold_overrides_both_stages_for_flash(self):
        env = {
            "TELEGRAM_BOT_TOKEN": "token",
            "DECISION_API_KEY": "key",
            "DECISION_PROVIDER": "perplexity",
            "SPAM_THRESHOLD": "0.86",
        }
        for action in ("log", "delete", "ban"):
            with self.subTest(action=action):
                config = Config.from_env({**env, "SPAM_ACTION": action})
                self.assertEqual(config.threshold_for("join"), 0.86)
                self.assertEqual(config.threshold_for("message"), 0.86)

    def test_local_endpoint_and_chat_allowlist(self):
        config = Config.from_env(
            {
                "TELEGRAM_BOT_TOKEN": "token",
                "DECISION_URL": "http://localhost:8000/v1/systemone",
                "DECISION_MODEL": "local",
                "ALLOWED_CHAT_IDS": "-1, -2",
            }
        )
        self.assertEqual(config.api_key, "")
        self.assertEqual(config.chat_ids, {-1, -2})

    def test_profile_settings_only_override_join_policy(self):
        env = {
            "TELEGRAM_BOT_TOKEN": "token",
            "DECISION_API_KEY": "key",
            "DECISION_PROVIDER": "perplexity",
            "SPAM_ACTION": "delete",
            "PROFILE_ACTION": "ban",
        }
        automatic = Config.from_env(env)
        self.assertEqual(automatic.action_for("join"), "ban")
        self.assertEqual(automatic.threshold_for("join"), 0.98)
        self.assertEqual(automatic.threshold_for("message"), 0.70)
        legacy = Config.from_env({**env, "SPAM_THRESHOLD": "0.50"})
        self.assertEqual(legacy.threshold_for("join"), 0.98)
        self.assertEqual(legacy.threshold_for("message"), 0.50)
        config = Config.from_env({**env, "SPAM_THRESHOLD": "0.8", "PROFILE_THRESHOLD": "0.95"})
        self.assertEqual(config.threshold_for("join"), 0.95)
        self.assertEqual(config.threshold_for("message"), 0.8)
        self.assertEqual(config.action_for("message"), "delete")

    def test_invalid_configuration_fails_at_startup(self):
        for key, value in [
            ("TELEGRAM_BOT_TOKEN", ""),
            ("DECISION_API_KEY", ""),
            ("SPAM_ACTION", "bann"),
            ("PROFILE_ACTION", "delete"),
            ("PROFILE_ACTION", ""),
            ("PROFILE_THRESHOLD", "bad"),
            ("PROFILE_THRESHOLD", "0"),
            ("PROFILE_THRESHOLD", "nan"),
            ("PROFILE_THRESHOLD", "1.1"),
            ("SPAM_THRESHOLD", ""),
            ("SPAM_THRESHOLD", "bad"),
            ("SPAM_THRESHOLD", "nan"),
            ("SPAM_THRESHOLD", "0"),
            ("SPAM_THRESHOLD", "1.5"),
            ("ALLOWED_CHAT_IDS", "1,abc"),
            ("DECISION_URL", "file:///tmp/model"),
        ]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                Config.from_env(
                    {"TELEGRAM_BOT_TOKEN": "token", "DECISION_API_KEY": "key", key: value}
                )


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.model = Decision(Config("token", "key"))

    @patch("antispam.api.post_json")
    def test_require_a_typed_finite_probability(self, post):
        for answer in [
            None,
            {},
            {"type": "score", "noul": 1},
            {"confidence": 0.99},
            *[{"type": "noul", "noul": value} for value in ["1", True, -0.1, 1.2, float("nan")]],
        ]:
            post.return_value = {"answers": {"spam": answer}}
            with self.subTest(answer=answer), self.assertRaises(ApiError):
                self.model.probability({})

    @patch("antispam.api.time.sleep")
    @patch("antispam.api.post_json")
    def test_one_retry_for_transient_failure(self, post, sleep):
        post.side_effect = [
            ApiError("Busy", 429, 1),
            {"answers": {"spam": {"type": "noul", "noul": 0.9}}},
        ]
        self.assertEqual(self.model.probability({}), 0.9)
        sleep.assert_called_once_with(1)
        self.assertEqual(post.call_count, 2)

    @patch("antispam.api.post_json")
    def test_no_retry_on_invalid_credentials(self, post):
        post.side_effect = ApiError("Unauthorized", 401)
        with self.assertRaises(ApiError):
            self.model.probability({})
        post.assert_called_once()

    @patch("antispam.api.post_json")
    def test_telegram_never_echoes_provider_error_details(self, post):
        post.return_value = {"ok": False, "error_code": 400, "description": "secret"}
        with self.assertRaises(ApiError) as raised:
            Telegram("secret").call("getChat", chat_id=1)
        self.assertNotIn("secret", str(raised.exception))

    @patch("antispam.__main__.time.sleep")
    def test_polling_obeys_retry_after_then_stops_on_conflict(self, sleep):
        bot = Mock()
        bot.telegram.updates.side_effect = [ApiError("Flood", 429, 12), ApiError("Conflict", 409)]
        with self.assertLogs("antispam.__main__"), self.assertRaisesRegex(SystemExit, "conflict"):
            poll(bot)
        sleep.assert_called_once_with(12)
