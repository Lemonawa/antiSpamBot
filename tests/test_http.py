"""Exercise the real JSON clients and poll loop against a loopback HTTP server."""

import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from antispam.__main__ import poll
from antispam.api import Decision, Telegram
from antispam.bot import Bot
from antispam.config import Config
from antispam.store import Store


class HttpTests(unittest.TestCase):
    def test_join_through_sixth_message(self):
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

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((self.path, self.headers.get("Authorization"), body))
                code = 200
                if self.path == "/botTEST/getUpdates" and len(requests) == 1:
                    result = {"ok": True, "result": updates}
                elif self.path == "/botTEST/getChat":
                    result = {"ok": True, "result": {"bio": "Hello world"}}
                elif self.path == "/v1/systemone":
                    result = {"answers": {"spam": {"type": "noul", "noul": 0.01}}}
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
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"
        config = Config("TEST", "local-key", url=base + "/v1/systemone")
        store = Store(Path(":memory:"))
        self.addCleanup(store.db.close)
        telegram = Telegram(config.token)
        telegram.base = base + "/botTEST/"
        with (
            patch.dict("os.environ", {"no_proxy": "127.0.0.1"}),
            self.assertRaisesRegex(SystemExit, "conflict"),
        ):
            poll(Bot(config, store, telegram, Decision(config)))

        first, lookup, *decisions, last = requests
        self.assertEqual(first[2]["offset"], 0)
        self.assertIn("chat_member", first[2]["allowed_updates"])
        self.assertEqual(lookup, ("/botTEST/getChat", None, {"chat_id": 123}))
        self.assertEqual(last[2]["offset"], 12)
        self.assertEqual(len(decisions), 6)
        for path, authorization, body in decisions:
            self.assertEqual(path, "/v1/systemone")
            self.assertEqual(authorization, "Bearer local-key")
            self.assertEqual(body["model"], config.model)
            self.assertEqual(body["questions"]["spam"]["type"], "noul")
            self.assertEqual(body["state"]["profile"]["bio"], "Hello world")
            self.assertNotIn("Post 5", json.dumps(body))
        self.assertEqual(decisions[-1][2]["state"]["message"]["text"], "Post 4")
