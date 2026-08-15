"""
Dev-mode login -- lets you exercise the dashboard, chat assistant and
activity feed locally before wiring up real OAuth app credentials. Not
mounted under /api/auth so it's obviously separate from the real provider
flows in app/auth/oauth.py.

Remove or gate this behind an environment flag before deploying publicly.
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, EmailStr

from app.core.database import get_db
from app.core.security import create_session_token, get_current_user

router = APIRouter(prefix="/api/dev", tags=["dev"])


class DevLoginRequest(BaseModel):
    email: EmailStr
    name: str = "Demo User"


@router.post("/login")
async def dev_login(req: DevLoginRequest):
    db = get_db()
    user = await db.users.find_one({"email": req.email})
    if not user:
        user = {
            "_id": str(uuid.uuid4()),
            "email": req.email,
            "name": req.name,
            "workspace_id": "default",
            "created_at": datetime.now(timezone.utc),
        }
        await db.users.insert_one(user)
    token = create_session_token(user["_id"], user["email"])
    return {"token": token, "user": {"email": user["email"], "name": user["name"]}}


@router.post("/seed-demo-events")
async def seed_demo_events(user=Depends(get_current_user)):
    """Drops some sample cross-tool events into Mongo so the timeline and
    AI assistant have something to show without real webhooks configured.
    Scoped to the calling account -- it will never show up for anyone else,
    and a real Jira/GitHub/Slack sync will replace it for that source."""
    from app.core.event_bus import normalise_event

    db = get_db()
    user_id = user["user_id"]
    samples = [
        normalise_event("github", "push", "amit pushed 3 commits to acme/api: fix auth refresh bug", "amit", "default", url="https://github.com/acme/api/compare/abc..def", user_id=user_id),
        normalise_event("jira", "ticket_created", "priya created DEV-214: Investigate slow checkout query", "priya", "default", url="https://acme.atlassian.net/browse/DEV-214", user_id=user_id),
        normalise_event("slack", "message", "New message in #backend: anyone seen the staging deploy fail?", "vikram", "default", user_id=user_id),
        normalise_event("confluence", "page_updated", "neha updated page \"API Auth Design\"", "neha", "default", user_id=user_id),
        normalise_event("github", "pr_opened", "amit opened PR #88: Refresh token rotation", "amit", "default", url="https://github.com/acme/api/pull/88", user_id=user_id),
        normalise_event("jira", "ticket_updated", "vikram updated DEV-198 (In Progress): Staging deploy pipeline flaky", "vikram", "default", url="https://acme.atlassian.net/browse/DEV-198", user_id=user_id),
    ]
    await db.events.insert_many(samples)
    return {"inserted": len(samples)}
