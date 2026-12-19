"""Exercise the real JSON clients and poll loop against a loopback HTTP server."""

import json
import threading
import time
import unittest
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from antispam.__main__ import poll
from antispam.api import Decision, Telegram
from antispam.bot import Bot
from antispam.config import Config
from antispam.providers import PROVIDERS
from antispam.store import Store


class HttpTests(unittest.TestCase):
    def test_join_through_sixth_message(self):
        for provider in PROVIDERS:
            with self.subTest(provider=provider), ExitStack() as cleanup:
                self.check_provider(provider, cleanup)

    def check_provider(self, provider, cleanup):
        user = {"id": 123, "first_name": "Test", "is_bot": False}
        event = {"date": int(time.time()), "chat": {"id": -1234, "type": "group"}, "from": user}
        updates = [
            {"update_id": 5, "message": {**event, "message_id": 9, "new_chat_members": [user]}},
            *[
                {
                    "update_id": 6 + n,
                    "message": {**event, "message_id": 10 + n, "text": f"Post {n}"},
                }
                for n in range(6)
            ],
        ]
        requests = []
        response = {"answers": {"spam": {"type": "noul", "noul": 0.01, "confidence": 0.99}}}
        if provider == "openai":
            response = {"answers": [{"type": "predicate", "name": "spam", "probability": 0.01}]}
        elif provider == "cloudflare":
            response = {"success": True, "errors": [], "result": response}

        provider_headers = {"authorization": "Bearer local-key"}
        if provider == "gemini":
            provider_headers = {"x-goog-api-key": "local-key"}
        elif provider == "microsoft":
            provider_headers = {"api-key": "local-key"}
        elif provider == "doubao":
            provider_headers["ark-beta-systemone-api"] = "true"
        elif provider == "strands":
            provider_headers = {}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                headers = {
                    k.lower(): v
                    for k, v in self.headers.items()
                    if k.lower()
                    in {"authorization", "x-goog-api-key", "api-key", "ark-beta-systemone-api"}
                }
                requests.append((self.path, headers, body))
                code = 200
                if self.path == "/botTEST/getUpdates" and len(requests) == 1:
                    result = {"ok": True, "result": updates}
                elif self.path == "/botTEST/getChat":
                    result = {"ok": True, "result": {"bio": "Hello world"}}
                elif self.path == "/inference":
                    result = response
                else:
                    code, result = 409, {"ok": False, "error_code": 409}
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(result).encode())

        try:
            server = HTTPServer(("127.0.0.1", 0), Handler)
        except PermissionError:
            self.skipTest("Loopback sockets unavailable")
        cleanup.callback(server.server_close)
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        cleanup.callback(thread.join)
        cleanup.callback(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"
        config = Config.from_env(
            {
                "TELEGRAM_BOT_TOKEN": "TEST",
                "DECISION_API_KEY": "" if provider == "strands" else "local-key",
                "DECISION_PROVIDER": provider,
                "DECISION_URL": base + "/inference",
                "DECISION_MODEL": "custom-route" if provider in {"microsoft", "tencent"} else "",
            }
        )
        store = Store(Path(":memory:"))
        cleanup.callback(store.db.close)
        telegram = Telegram(config.token)
        telegram.base = base + "/botTEST/"
        with (
            patch.dict("os.environ", {"no_proxy": "127.0.0.1"}),
            self.assertLogs("antispam.bot") as logs,
            self.assertRaisesRegex(SystemExit, "conflict"),
        ):
            poll(Bot(config, store, telegram, Decision(config)))

        first, lookup, *decisions, last = requests
        self.assertEqual(len(logs.output), 6)
        for line in logs.output:
            self.assertIn("probability=0.01000 spam=False", line)
        self.assertEqual(first[2]["offset"], 0)
        self.assertIn("chat_member", first[2]["allowed_updates"])
        self.assertEqual(lookup, ("/botTEST/getChat", {}, {"chat_id": 123}))
        self.assertEqual(first[1], {})
        self.assertEqual(last[1], {})
        self.assertEqual(last[2]["offset"], 12)
        self.assertEqual(len(decisions), 6)
        for index, (path, headers, body) in enumerate(decisions):
            self.assertEqual(path, "/inference")
            self.assertEqual(headers, provider_headers)
            if provider == "strands":
                self.assertNotIn("model", body)
            else:
                self.assertEqual(body["model"], config.model)
            if provider == "openai":
                self.assertEqual(body["questions"][0]["type"], "predicate")
                self.assertEqual(body["questions"][0]["name"], "spam")
                self.assertEqual(body["input"][0]["role"], "user")
                part = body["input"][0]["content"][0]
                self.assertEqual(part["type"], "input_json")
                state = part["data"]
            else:
                question = body["questions"]["spam"]
                self.assertEqual(question["type"], "noul")
                if provider == "gemini":
                    self.assertEqual(
                        set(question["criteria"]), {"true_description", "false_description"}
                    )
                    state = json.loads(body["input"])
                elif provider == "strands":
                    state = json.loads(body["state"])
                else:
                    self.assertEqual(set(question["criteria"]), {"true", "false"})
                    state = body["state"]
            self.assertEqual(state["stage"], "message" if index else "join")
            if index:
                self.assertNotIn("profile", state)
                self.assertEqual(state["message"]["text"], f"Post {index - 1}")
                self.assertEqual(len(state["previous_messages"]), index - 1)
            else:
                self.assertEqual(state["profile"]["bio"], "Hello world")
            self.assertNotIn("Post 5", json.dumps(body))
