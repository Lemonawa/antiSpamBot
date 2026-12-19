"""SQLite state for a single ordered getUpdates consumer."""

import json
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

MESSAGE_LIMIT = 5
DAY = 86400
Member = tuple[int, int]


@dataclass
class Watch:
    joined: int
    ids: list[int]
    history: list[dict]


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            PRAGMA journal_mode = WAL;
            PRAGMA secure_delete = ON;
            CREATE TABLE IF NOT EXISTS cursor (
                singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                next_id INTEGER NOT NULL, saved INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS requests (
                chat INTEGER, user INTEGER, requested INTEGER, bio TEXT,
                PRIMARY KEY (chat, user)
            );
            CREATE TABLE IF NOT EXISTS watches (
                chat INTEGER, user INTEGER, joined INTEGER NOT NULL, bio TEXT,
                ids TEXT, history TEXT, PRIMARY KEY (chat, user)
            );
            -- Discard bios cached by older versions without resetting message progress.
            UPDATE watches SET bio = NULL WHERE bio IS NOT NULL;
        """)

    def offset(self) -> int:
        # Telegram may randomize the next update ID after a week of inactivity.
        row = self.db.execute(
            "SELECT next_id FROM cursor WHERE saved > ?", (time.time() - 6 * DAY,)
        ).fetchone()
        return row[0] if row else 0

    def advance(self, update_id: int) -> None:
        self.db.execute("REPLACE INTO cursor VALUES (1, ?, ?)", (update_id + 1, int(time.time())))

    def remember_request(self, member: Member, date: int, bio: str | None) -> None:
        self.db.execute("REPLACE INTO requests VALUES (?, ?, ?, ?)", (*member, date, bio))

    def take_bio(self, member: Member, joined: int) -> str | None:
        row = self.db.execute(
            "SELECT requested, bio FROM requests WHERE chat = ? AND user = ?",
            member,
        ).fetchone()
        self.db.execute("DELETE FROM requests WHERE chat = ? AND user = ?", member)
        return row[1] if row and 0 <= joined - row[0] < DAY else None

    def begin(self, member: Member, date: int) -> bool:
        # Both join notifications describe the same instant. A later join
        # replaces stale progress if Telegram no longer has the leave update.
        result = self.db.execute(
            """INSERT INTO watches (chat, user, joined, ids, history)
               VALUES (?, ?, ?, '[]', '[]')
               ON CONFLICT(chat, user) DO UPDATE SET
                   joined = excluded.joined, bio = NULL, ids = '[]', history = '[]'
               WHERE excluded.joined > watches.joined + 120""",
            (*member, date),
        )
        return result.rowcount == 1

    def watch(self, member: Member) -> Watch | None:
        row = self.db.execute(
            """SELECT joined, ids, history FROM watches
               WHERE chat = ? AND user = ? AND ids IS NOT NULL""",
            member,
        ).fetchone()
        if row:
            return Watch(row[0], json.loads(row[1]), json.loads(row[2]))
        return None

    def save(self, member: Member, watch: Watch) -> None:
        self.db.execute(
            "UPDATE watches SET ids = ?, history = ? WHERE chat = ? AND user = ?",
            (json.dumps(watch.ids), json.dumps(watch.history), *member),
        )

    def finish(self, member: Member) -> None:
        # Suppress a second join notification after an immediate ban. No
        # evidence or message IDs survive completion.
        self.db.execute(
            "UPDATE watches SET bio = NULL, ids = NULL, history = NULL WHERE chat = ? AND user = ?",
            member,
        )

    def forget(self, chat: int, user: int | None = None) -> None:
        condition, params = (
            ("chat = ?", (chat,)) if user is None else ("chat = ? AND user = ?", (chat, user))
        )
        for table in ("watches", "requests"):
            self.db.execute(f"DELETE FROM {table} WHERE {condition}", params)

    def migrate(self, old: int, new: int) -> None:
        for table in ("watches", "requests"):
            self.db.execute(f"UPDATE OR REPLACE {table} SET chat = ? WHERE chat = ?", (new, old))

    def prune(self) -> None:
        now = time.time()
        with self.db:
            self.db.execute("DELETE FROM requests WHERE requested < ?", (now - DAY,))
            self.db.execute("DELETE FROM watches WHERE ids IS NULL AND joined < ?", (now - 120,))
            self.db.execute(
                "UPDATE watches SET history = '[]' WHERE joined < ? AND history != '[]'",
                (now - DAY,),
            )
