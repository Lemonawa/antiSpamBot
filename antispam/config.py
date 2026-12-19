"""Runtime configuration from environment variables."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_URL = "https://api.typesafe.ai/v1/systemone"


@dataclass(frozen=True)
class Config:
    token: str = field(repr=False)
    api_key: str = field(repr=False)
    url: str = DEFAULT_URL
    model: str = "jev-1.16.0"
    threshold: float = 0.98
    action: str = "log"
    chat_ids: frozenset[int] = frozenset()
    database: Path = Path("data/antispam.sqlite3")

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Config":
        token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
        if not token or "/" in token:
            raise ValueError("Set TELEGRAM_BOT_TOKEN to a BotFather token")
        key = env.get("DECISION_API_KEY", "").strip()
        url = env.get("DECISION_URL", cls.url).strip()
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username:
            raise ValueError("DECISION_URL must be a full HTTP(S) endpoint without credentials")
        if not key and url == DEFAULT_URL:
            raise ValueError("Set DECISION_API_KEY for TypeSafe")
        model = env.get("DECISION_MODEL", cls.model).strip()
        if not model:
            raise ValueError("DECISION_MODEL must not be empty")
        action = env.get("SPAM_ACTION", cls.action).strip()
        if action not in {"log", "delete", "ban"}:
            raise ValueError("SPAM_ACTION must be log, delete or ban")
        try:
            threshold = float(env.get("SPAM_THRESHOLD", cls.threshold))
        except ValueError:
            threshold = 0
        if not 0 < threshold <= 1:
            raise ValueError("SPAM_THRESHOLD must be greater than 0 and at most 1")
        ids = env.get("ALLOWED_CHAT_IDS", "").strip()
        try:
            chats = frozenset(map(int, ids.split(","))) if ids else frozenset()
        except ValueError:
            raise ValueError("ALLOWED_CHAT_IDS must contain comma-separated group IDs") from None
        return cls(
            token=token,
            api_key=key,
            url=url,
            model=model,
            threshold=threshold,
            action=action,
            chat_ids=chats,
            database=Path(env.get("DATABASE_PATH", cls.database)),
        )
