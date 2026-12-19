"""Runtime configuration from environment variables."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from .providers import JEV, PERPLEXITY_FLASH, PROVIDERS

DEFAULT_THRESHOLD = 0.98


def threshold_from_env(env: Mapping[str, str], key: str) -> float | None:
    if key not in env:
        return None
    try:
        return float(env[key])
    except ValueError:
        raise ValueError(f"{key} must be a number") from None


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
    profile_action: str | None = None
    profile_threshold: float | None = None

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
        if self.action not in {"log", "delete", "ban"}:
            raise ValueError("SPAM_ACTION must be log, delete or ban")
        if self.profile_action not in {None, "log", "ban"}:
            raise ValueError("PROFILE_ACTION must be log or ban")
        for key, value in (
            ("SPAM_THRESHOLD", self.threshold),
            ("PROFILE_THRESHOLD", self.profile_threshold),
        ):
            if value is not None and not 0 < value <= 1:
                raise ValueError(f"{key} must be greater than 0 and at most 1")

    def action_for(self, stage: str) -> str:
        if stage == "join":
            return self.profile_action or ("ban" if self.action == "ban" else "log")
        return self.action

    def threshold_for(self, stage: str) -> float:
        if stage == "join" and self.profile_threshold is not None:
            return self.profile_threshold
        # An explicit profile policy must not inherit a low message cutoff.
        if self.threshold is not None and (stage != "join" or self.profile_action is None):
            return self.threshold
        if self.provider == "perplexity" and self.model == PERPLEXITY_FLASH.model:
            if stage == "join":
                return 0.90 if self.action_for(stage) == "log" else DEFAULT_THRESHOLD
            return {"log": 0.50, "delete": 0.70}.get(self.action, DEFAULT_THRESHOLD)
        return DEFAULT_THRESHOLD

    @classmethod
    def from_env(cls, env: Mapping[str, str], *, require_telegram: bool = True) -> "Config":
        token = env.get("TELEGRAM_BOT_TOKEN", "").strip() if require_telegram else ""
        if require_telegram and (not token or "/" in token):
            raise ValueError("Set TELEGRAM_BOT_TOKEN to a BotFather token")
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
            threshold=threshold_from_env(env, "SPAM_THRESHOLD"),
            profile_threshold=threshold_from_env(env, "PROFILE_THRESHOLD"),
            action=env.get("SPAM_ACTION", cls.action).strip(),
            profile_action=env["PROFILE_ACTION"].strip() if "PROFILE_ACTION" in env else None,
            chat_ids=chats,
            database=Path(env.get("DATABASE_PATH", cls.database)),
        )
