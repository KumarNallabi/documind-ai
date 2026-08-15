"""
Single entrypoint for all inbound webhooks. Each tool posts its native
payload here, we verify it, work out which DevHub account it belongs to,
normalise it into the common DevHub event schema, persist it to Mongo, and
publish it on the in-process event bus so the live dashboard (over
WebSocket) and the AI assistant both see it instantly.

Ownership resolution: a webhook payload has no DevHub session, so we match
it against the `integrations` collection using whatever identifying info
each provider includes (repo owner login, Slack team id, or the Jira/
Confluence site domain). If nothing matches, the event is still stored
(useful for debugging) but is not attached to any user, so it stays out of
everyone's feed and the live WebSocket -- see core/event_bus.py.
"""
import re
from urllib.parse import urlsplit

from fastapi import APIRouter, Request, Header, HTTPException

from app.core.database import get_db
from app.core.event_bus import event_bus
from app.integrations.github import verify_signature as verify_github, normalise_github_event
from app.integrations.slack import verify_signature as verify_slack, normalise_slack_event
from app.integrations.jira import normalise_jira_event
from app.integrations.confluence import normalise_confluence_event

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])

# All DevHub accounts currently share one workspace. Ownership within that
# shared workspace is still enforced per-event via user_id (see below and
# core/event_bus.py / routers/events.py).
DEFAULT_WORKSPACE = "default"


async def _resolve_github_user(payload: dict) -> str | None:
    db = get_db()
    owner = ((payload.get("repository") or {}).get("owner") or {}).get("login")
    if not owner:
        return None
    doc = await db.integrations.find_one({
        "provider": "github",
        "meta.login": {"$regex": f"^{re.escape(owner)}$", "$options": "i"},
    })
    return doc["user_id"] if doc else None


async def _resolve_slack_user(payload: dict) -> str | None:
    db = get_db()
    team_id = payload.get("team_id")
    if not team_id:
        return None
    doc = await db.integrations.find_one({
        "provider": "slack",
        "meta.team_id": team_id,
    })
    return doc["user_id"] if doc else None


async def _resolve_atlassian_user(self_url: str | None) -> str | None:
    """Shared by Jira and Confluence -- both live under the same Atlassian
    site, and DevHub stores that connection once, under provider='atlassian'."""
    if not self_url:
        return None
    netloc = urlsplit(self_url).netloc
    if not netloc:
        return None
    db = get_db()
    doc = await db.integrations.find_one({
        "provider": "atlassian",
        "meta.site_url": {"$regex": re.escape(netloc), "$options": "i"},
    })
    return doc["user_id"] if doc else None


async def _persist_and_broadcast(event: dict | None):
    if event is None:
        return
    db = get_db()
    await db.events.insert_one(dict(event))
    await event_bus.publish(event["workspace_id"], event)


@router.post("/github")
async def github_webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None),
    x_github_event: str | None = Header(default=None),
):
    body = await request.body()

    if not verify_github(body, x_hub_signature_256):
        raise HTTPException(401, "Invalid GitHub webhook signature")

    payload = await request.json()
    user_id = await _resolve_github_user(payload)

    event = normalise_github_event(
        x_github_event or "",
        payload,
        DEFAULT_WORKSPACE,
        user_id=user_id,
    )

    await _persist_and_broadcast(event)

    return {"status": "ok"}


@router.post("/slack")
async def slack_webhook(
    request: Request,
    x_slack_signature: str | None = Header(default=None),
    x_slack_request_timestamp: str | None = Header(default=None),
):
    body = await request.body()
    payload = await request.json()

    # Slack URL verification handshake
    if payload.get("type") == "url_verification":
        return {"challenge": payload.get("challenge")}

    if not verify_slack(x_slack_request_timestamp or "", body, x_slack_signature):
        raise HTTPException(401, "Invalid Slack signature")

    user_id = await _resolve_slack_user(payload)
    event = normalise_slack_event(payload, DEFAULT_WORKSPACE, user_id=user_id)
    await _persist_and_broadcast(event)
    return {"status": "ok"}


@router.post("/jira")
async def jira_webhook(request: Request):
    payload = await request.json()
    self_url = (payload.get("issue") or {}).get("self")
    user_id = await _resolve_atlassian_user(self_url)
    event = normalise_jira_event(payload, DEFAULT_WORKSPACE, user_id=user_id)
    await _persist_and_broadcast(event)
    return {"status": "ok"}


@router.post("/confluence")
async def confluence_webhook(request: Request):
    payload = await request.json()
    self_url = (payload.get("page") or {}).get("self")
    user_id = await _resolve_atlassian_user(self_url)
    event = normalise_confluence_event(payload, DEFAULT_WORKSPACE, user_id=user_id)
    await _persist_and_broadcast(event)
    return {"status": "ok"}
