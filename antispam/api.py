"""JSON clients for Telegram and Decision APIs. Keep credentials and input out of errors."""

import json
import time
from contextlib import suppress
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .config import Config
from .providers import PROVIDERS

UPDATES = ["chat_member", "my_chat_member", "chat_join_request", "message"]


class ApiError(Exception):
    def __init__(self, reason: str, status: int = 0, retry_after: int = 0):
        super().__init__(reason)
        self.status = status
        self.retry_after = retry_after


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def post_json(
    url: str, body: dict, *, headers: dict[str, str] | None = None, timeout: int = 10
) -> dict:
    headers = {"Content-Type": "application/json", **(headers or {})}
    try:
        request = Request(url, json.dumps(body, ensure_ascii=False).encode(), headers)
        try:
            response = build_opener(_NoRedirect).open(request, timeout=timeout)
        except HTTPError as error:
            with error:
                delay = error.headers.get("Retry-After", "")
                retry = int(delay) if delay.isdecimal() else 0
                if error.code == 429:
                    with suppress(ValueError, TypeError, KeyError):
                        retry = int(json.load(error)["parameters"]["retry_after"])
                raise ApiError(f"HTTP {error.code}", error.code, retry) from None
        with response:
            result = json.load(response)
    except (OSError, HTTPException, ValueError) as error:
        raise ApiError(type(error).__name__) from None
    if not isinstance(result, dict):
        raise ApiError("Expected a JSON object")
    return result


class Telegram:
    def __init__(self, token: str):
        self.base = f"https://api.telegram.org/bot{token}/"

    def call(self, method: str, **params):
        result = post_json(self.base + method, params, timeout=params.get("timeout", 0) + 10)
        if result.get("ok") is not True or "result" not in result:
            raise ApiError(
                f"{method} failed",
                result.get("error_code", 0),
                result.get("parameters", {}).get("retry_after", 0),
            )
        return result["result"]

    def updates(self, offset: int) -> list[dict]:
        return self.call("getUpdates", offset=offset, timeout=30, allowed_updates=UPDATES)


class Decision:
    def __init__(self, config: Config):
        self.config = config
        self.provider = PROVIDERS[config.provider]

    def probability(self, state: dict) -> float:
        probability, _ = self.predict(state)
        return probability

    def predict(self, state: dict) -> tuple[float, int | None]:
        """Return a spam probability and the input token count when reported."""
        body = self.provider.body(self.config.model, state)
        headers = self.provider.headers(self.config.api_key)
        try:
            result = post_json(self.config.url, body, headers=headers)
        except ApiError as error:
            transient = error.status in {0, 408, 429} or error.status >= 500
            if not transient or error.retry_after > 2:
                raise
            time.sleep(max(error.retry_after, 0.5))
            result = post_json(self.config.url, body, headers=headers)
        if result.get("error") or result.get("errors") or result.get("success") is False:
            raise ApiError("Decision service returned an error")
        try:
            result = self.provider.unwrap(result)
            value = self.provider.answer(result)
        except (KeyError, TypeError, ValueError):
            raise ApiError("Invalid spam probability from Decision") from None
        if type(value) not in (float, int) or not 0 <= value <= 1:
            raise ApiError("Invalid spam probability from Decision")
        usage = result.get("usage")
        tokens = None
        if isinstance(usage, dict):
            count = usage.get("input_tokens", usage.get("total_input_tokens"))
            if type(count) is int and count >= 0:
                tokens = count
        return float(value), tokens
