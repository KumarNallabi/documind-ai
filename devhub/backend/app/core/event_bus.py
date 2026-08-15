"""
Lightweight in-process event bus.

Kafka is overkill for a single-process / single-instance deployment of this
project, so instead we use an asyncio pub/sub pattern: every webhook handler
publishes a normalised "event" dict here, it gets persisted to MongoDB, and
then broadcast to any connected WebSocket clients (the live activity feed
on the dashboard) in real time.

If you outgrow a single process later, swap `EventBus` for a Redis Pub/Sub
backed implementation (redis.asyncio supports an almost identical publish/
subscribe API) without touching the callers.
"""
import asyncio
import json
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket


class EventBus:
    def __init__(self) -> None:
        # workspace_id -> { websocket: user_id }
        self._subscribers: dict[str, dict[WebSocket, str]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, workspace_id: str, ws: WebSocket, user_id: str) -> None:
        await ws.accept()
        async with self._lock:
            self._subscribers.setdefault(workspace_id, {})[ws] = user_id

    async def disconnect(self, workspace_id: str, ws: WebSocket) -> None:
        async with self._lock:
            if workspace_id in self._subscribers:
                self._subscribers[workspace_id].pop(ws, None)

    async def publish(self, workspace_id: str, event: dict[str, Any]) -> None:
        """Broadcast a normalised event to connected clients for the workspace
        -- but only the ones who own it. Events with no resolved user_id (e.g.
        a webhook DevHub couldn't match to an integration) are withheld from
        everyone rather than broadcast to all, since we can't safely attribute
        them to anyone."""
        event_user_id = event.get("user_id")
        if not event_user_id:
            return

        payload = json.dumps(event, default=str)
        dead: list[WebSocket] = []
        async with self._lock:
            subs = list(self._subscribers.get(workspace_id, {}).items())
        for ws, sub_user_id in subs:
            if sub_user_id != event_user_id:
                continue
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._subscribers.get(workspace_id, {}).pop(ws, None)


event_bus = EventBus()


def normalise_event(
    source: str,
    event_type: str,
    title: str,
    actor: str,
    workspace_id: str,
    raw: dict | None = None,
    url: str | None = None,
    extra: dict | None = None,
    user_id: str | None = None,
) -> dict:
    """Shape every GitHub / Slack / Jira / Confluence payload into one common schema
    so the frontend timeline and the AI assistant only ever deal with one format.

    user_id ties the event to the DevHub account it belongs to. Webhook-sourced
    events resolve this by matching the payload against the integrations
    collection (see routers/webhooks.py); it may be None if no match is found,
    in which case the event is stored for debugging but withheld from every
    user's feed and the live WebSocket rather than shown to everyone."""
    return {
        "source": source,            # github | slack | jira | confluence
        "event_type": event_type,    # push | pr_opened | message | ticket_created ...
        "title": title,
        "actor": actor,
        "workspace_id": workspace_id,
        "user_id": user_id,
        "url": url,
        "extra": extra or {},
        "created_at": datetime.now(timezone.utc),
    }
