"""Select evidence from Telegram without forwarding complete updates or file IDs."""

from collections.abc import Iterator

# Telegram may include a second field for backward compatibility (e.g. photo
# alongside live_photo). Count the enclosing message exactly once.
CONTENT = (
    "rich_message",
    "text",
    "animation",
    "audio",
    "live_photo",
    "document",
    "paid_media",
    "photo",
    "sticker",
    "story",
    "video",
    "video_note",
    "voice",
    "checklist",
    "contact",
    "dice",
    "game",
    "poll",
    "venue",
    "location",
    "invoice",
    "widget",
)


def profile(user: dict, bio: str | None) -> dict:
    return {
        "first_name": user["first_name"],
        "last_name": user.get("last_name"),
        "username": user.get("username"),
        "bio": bio,
        "avatar": None,  # Reserved for a future vision-capable model.
    }


def _rich_text(value) -> Iterator[str]:
    if isinstance(value, list):
        for child in value:
            yield from _rich_text(child)
    elif isinstance(value, dict):
        for key, child in value.items():
            if isinstance(child, str) and key in {"text", "url", "title", "alt_text"}:
                yield child
            elif isinstance(child, (list, dict)):
                yield from _rich_text(child)


def evidence(message: dict) -> dict | None:
    kind = next((key for key in CONTENT if key in message), None)
    if kind is None:
        return None  # Service message
    parts = [message.get("text", ""), message.get("caption", "")]
    if kind in {"rich_message", "checklist"}:
        parts.extend(_rich_text(message[kind]))
    elif kind == "poll":
        poll = message["poll"]
        parts.append(poll["question"])
        parts.extend(option["text"] for option in poll["options"])
    elif kind in {"audio", "document", "video", "animation", "sticker", "game", "invoice"}:
        parts.extend(message[kind].get(key, "") for key in ("file_name", "title", "emoji"))

    # Text links can display harmless anchor text while hiding a different URL.
    for field in ("entities", "caption_entities"):
        parts.extend(e["url"] for e in message.get(field, []) if e["type"] == "text_link")
    for row in message.get("reply_markup", {}).get("inline_keyboard", []):
        for button in row:
            parts.extend([button["text"], button.get("url", "")])
    text = "\n".join(filter(None, parts))
    if len(text) > 5000:
        text = text[:3000] + " … " + text[-2000:]
    return {"kind": kind, "text": text, "forwarded": "forward_origin" in message}
