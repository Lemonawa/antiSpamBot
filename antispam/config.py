"""Runtime configuration from environment variables."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from .providers import JEV, PERPLEXITY_FLASH, PROVIDERS

DEFAULT_THRESHOLD = 0.98


@dataclass(frozen=True)
class Config:
    token: str = field(repr=False)
    api_key: str = field(repr=False)
    url: str = ""
    model: str = ""
    threshold: float | None = None
    action: str = "log"
    chat_ids: frozenset[int] = frozenset()
    database: Path = Path("data/antispam.sqlite3")
    # Keep existing keys on their original endpoint when no provider was specified.
    provider: str = "systemone"

    def __post_init__(self) -> None:
        preset = PROVIDERS.get(self.provider)
        if preset is None:
            raise ValueError(f"DECISION_PROVIDER must be one of {', '.join(PROVIDERS)}")
        if not self.url:
            object.__setattr__(self, "url", preset.url)
        if not self.model:
            object.__setattr__(self, "model", preset.model)
        if not self.url:
            raise ValueError(f"Set DECISION_URL for {self.provider}")
        if not self.model:
            raise ValueError(
                f"Set DECISION_MODEL to the deployment or route name for {self.provider}"
            )
        parsed = urlsplit(self.url)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.fragment
        ):
            raise ValueError(
                "DECISION_URL must be a full HTTP(S) endpoint without credentials or fragments"
            )
        # An old .env may still contain the previous provider's URL and model.
        if self.provider != "systemone":
            for other in PROVIDERS.values():
                if other is not preset and other.url and self.url == other.url:
                    raise ValueError("DECISION_URL conflicts with DECISION_PROVIDER")
        optional_key = self.provider == "strands" or (
            self.provider == "systemone" and self.url != JEV.url
        )
        if not self.api_key and not optional_key:
            raise ValueError(f"Set DECISION_API_KEY for {self.provider}")
        if self.threshold is not None and not 0 < self.threshold <= 1:
            raise ValueError("SPAM_THRESHOLD must be greater than 0 and at most 1")

    def threshold_for(self, stage: str) -> float:
        if self.threshold is not None:
            return self.threshold
        # The Flash evaluation covered individual messages only.
        if (
            stage == "message"
            and self.provider == "perplexity"
            and self.model == PERPLEXITY_FLASH.model
        ):
            return {"log": 0.50, "delete": 0.70}.get(self.action, DEFAULT_THRESHOLD)
        return DEFAULT_THRESHOLD

    @classmethod
    def from_env(cls, env: Mapping[str, str], *, require_telegram: bool = True) -> "Config":
        token = env.get("TELEGRAM_BOT_TOKEN", "").strip() if require_telegram else ""
        if require_telegram and (not token or "/" in token):
            raise ValueError("Set TELEGRAM_BOT_TOKEN to a BotFather token")
        action = env.get("SPAM_ACTION", cls.action).strip()
        if action not in {"log", "delete", "ban"}:
            raise ValueError("SPAM_ACTION must be log, delete or ban")
        try:
            threshold = float(env["SPAM_THRESHOLD"]) if "SPAM_THRESHOLD" in env else None
        except ValueError:
            raise ValueError("SPAM_THRESHOLD must be a number") from None
        ids = env.get("ALLOWED_CHAT_IDS", "").strip()
        try:
            chats = frozenset(map(int, ids.split(","))) if ids else frozenset()
        except ValueError:
            raise ValueError("ALLOWED_CHAT_IDS must contain comma-separated group IDs") from None
        return cls(
            token=token,
            provider=env.get("DECISION_PROVIDER", cls.provider).strip().lower(),
            api_key=env.get("DECISION_API_KEY", "").strip(),
            url=env.get("DECISION_URL", "").strip(),
            model=env.get("DECISION_MODEL", "").strip(),
            threshold=threshold,
            action=action,
            chat_ids=chats,
            database=Path(env.get("DATABASE_PATH", cls.database)),
        )
