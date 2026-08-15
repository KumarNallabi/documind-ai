"""Slack Events API signature verification + normalisation into DevHub events."""
import hashlib
import hmac
import time

from app.core.config import get_settings
from app.core.event_bus import normalise_event

settings = get_settings()


def verify_signature(timestamp: str, body: bytes, signature: str | None) -> bool:
    if not settings.SLACK_SIGNING_SECRET:
        return True
    if not signature or not timestamp:
        return False
    if abs(time.time() - int(timestamp)) > 60 * 5:
        return False  # replay attack protection
    base = f"v0:{timestamp}:{body.decode()}"
    expected = "v0=" + hmac.new(
        settings.SLACK_SIGNING_SECRET.encode(), base.encode(), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def normalise_slack_event(payload: dict, workspace_id: str, user_id: str | None = None) -> dict | None:
    event = payload.get("event", {})
    event_type = event.get("type")

    if event_type == "message" and not event.get("bot_id"):
        text = event.get("text", "")
        return normalise_event(
            source="slack",
            event_type="message",
            title=f"New message in #{event.get('channel', 'channel')}: {text[:120]}",
            actor=event.get("user", "someone"),
            workspace_id=workspace_id, user_id=user_id,
            extra={"channel": event.get("channel"), "text": text},
        )

    if event_type == "app_mention":
        return normalise_event(
            source="slack",
            event_type="mention",
            title=f"DevHub bot was mentioned in #{event.get('channel')}",
            actor=event.get("user", "someone"),
            workspace_id=workspace_id, user_id=user_id,
            extra={"channel": event.get("channel"), "text": event.get("text")},
        )

    return None
