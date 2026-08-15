"""
OAuth2 flows for GitHub, Slack and Atlassian (Jira + Confluence share one
Atlassian OAuth app, scoped per-product). Each flow follows the same shape:

  1. GET  /api/auth/{provider}/login     -> redirect user to provider consent
  2. GET  /api/auth/{provider}/callback  -> exchange code for tokens, store
                                             them against the logged-in user,
                                             redirect back to the dashboard

Tokens are stored in the `integrations` Mongo collection, one document per
(user_id, provider), so a single DevHub account can have GitHub + Slack +
Jira + Confluence all connected at once -- linking/unlinking any one of them
doesn't touch the others, and every connected tool immediately starts
emitting events into the same unified feed.
"""
import email

import secrets
import uuid
from datetime import datetime, timezone

import httpx

from fastapi import APIRouter, Request, HTTPException, Depends, Query
from fastapi.responses import RedirectResponse, JSONResponse

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_session_token, get_current_user, decode_session_token

router = APIRouter(prefix="/api/auth", tags=["auth"])
settings = get_settings()

# In-memory OAuth "state" store (CSRF protection). For multi-instance
# deployments back this with Mongo/Redis instead.
_pending_states: dict[str, dict] = {}


def _new_state(extra: dict) -> str:
    state = secrets.token_urlsafe(24)
    _pending_states[state] = extra
    return state


def _pop_state(state: str) -> dict:
    data = _pending_states.pop(state, None)
    if data is None:
        raise HTTPException(400, "Invalid or expired OAuth state")
    return data


async def _get_or_create_user(email: str, name: str) -> str:
    db = get_db()
    user = await db.users.find_one({"email": email})
    if user:
        return str(user["_id"])
    doc = {
        "_id": str(uuid.uuid4()),
        "email": email,
        "name": name,
        "workspace_id": str(uuid.uuid4()),
        "created_at": datetime.now(timezone.utc),
    }
    await db.users.insert_one(doc)
    return doc["_id"]


async def _save_integration(user_id: str, provider: str, tokens: dict, meta: dict):
    db = get_db()
    await db.integrations.update_one(
        {"user_id": user_id, "provider": provider},
        {"$set": {
            "user_id": user_id,
            "provider": provider,
            "tokens": tokens,
            "meta": meta,
            "connected_at": datetime.now(timezone.utc),
        }},
        upsert=True,
    )



@router.get("/github/connect")
async def github_connect(token: str = Query(...)):
    """
    Browser-navigable entry point. The frontend links straight to this URL
    (with the session token as a query param, since a full-page navigation
    can't attach an Authorization header), so this decodes the token itself
    instead of relying on the HTTPBearer dependency.
    """
    payload = decode_session_token(token)

    state = _new_state({
        "provider": "github",
        "user_id": payload["sub"],
        "email": payload["email"],
    })

    url = (
        "https://github.com/login/oauth/authorize"
        f"?client_id={settings.GITHUB_CLIENT_ID}"
        f"&redirect_uri={settings.GITHUB_REDIRECT_URI}"
        f"&scope=repo,read:user,user:email,admin:repo_hook"
        f"&state={state}"
    )

    return RedirectResponse(url)
# --------------------------------------------------------------------------
# GitHub
# --------------------------------------------------------------------------


@router.get("/github/callback")
async def github_callback(code: str, state: str):
    state_data = _pop_state(state)

    user_id = state_data["user_id"]
    email = state_data["email"]
    async with httpx.AsyncClient() as client:
        token_res = await client.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": settings.GITHUB_CLIENT_ID,
                "client_secret": settings.GITHUB_CLIENT_SECRET,
                "code": code,
                "redirect_uri": settings.GITHUB_REDIRECT_URI,
            },
        )
        token_data = token_res.json()
        access_token = token_data.get("access_token")
        if not access_token:
            raise HTTPException(400, f"GitHub OAuth failed: {token_data}")

        user_res = await client.get(
            "https://api.github.com/user",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        gh_user = user_res.json()

    # email = gh_user.get("email") or f"{gh_user['login']}@users.noreply.github.com"
    # user_id = await _get_or_create_user(email, gh_user.get("name") or gh_user["login"])
    # await _save_integration(user_id, "github", token_data, {
    #     "login": gh_user["login"], "avatar_url": gh_user.get("avatar_url"),
    # })
    

    # session_token = create_session_token(user_id, email)
    # return RedirectResponse(f"{settings.FRONTEND_URL}/auth-success.html?token={session_token}&provider=github")

    await _save_integration(
    user_id,
    "github",
    token_data,
    {
        "login": gh_user["login"],
        "avatar_url": gh_user.get("avatar_url"),
    },
    )

    session_token = create_session_token(user_id, email)

    return RedirectResponse(
    f"{settings.FRONTEND_URL}/auth-success.html?token={session_token}&provider=github"
    )
# --------------------------------------------------------------------------
# Slack
# --------------------------------------------------------------------------

###-----------connecting to slack
@router.get("/slack/connect")
async def slack_connect(token: str = Query(...)):
    """Browser-navigable entry point (see github_connect for why token is a
    query param rather than an Authorization header)."""
    payload = decode_session_token(token)

    state = _new_state({
        "provider": "slack",
        "user_id": payload["sub"],
        "email": payload["email"],
    })

    url = (
        "https://slack.com/oauth/v2/authorize"
        f"?client_id={settings.SLACK_CLIENT_ID}"
        f"&scope=channels:history,channels:read,chat:write,users:read,team:read"
        f"&redirect_uri={settings.SLACK_REDIRECT_URI}"
        f"&state={state}"
    )

    return RedirectResponse(url)

@router.get("/slack/callback")
async def slack_callback(code: str, state: str):
    state_data = _pop_state(state)

    user_id = state_data["user_id"]
    email = state_data["email"]
    async with httpx.AsyncClient() as client:
        token_res = await client.post(
            "https://slack.com/api/oauth.v2.access",
            data={
                "client_id": settings.SLACK_CLIENT_ID,
                "client_secret": settings.SLACK_CLIENT_SECRET,
                "code": code,
                "redirect_uri": settings.SLACK_REDIRECT_URI,
            },
        )
        token_data = token_res.json()
        if not token_data.get("ok"):
            raise HTTPException(400, f"Slack OAuth failed: {token_data}")

    # authed_user = token_data.get("authed_user", {})
    # team = token_data.get("team", {})
    # # Slack doesn't always return an email on the bot install flow -- fall
    # # back to a team-scoped synthetic identity if needed.
    # email = authed_user.get("email") or f"{team.get('id','team')}@slack.devhub.local"
    # user_id = await _get_or_create_user(email, team.get("name", "Slack User"))
    # await _save_integration(user_id, "slack", token_data, {
    #     "team_id": team.get("id"), "team_name": team.get("name"),
    # })

    # session_token = create_session_token(user_id, email)
    # return RedirectResponse(f"{settings.FRONTEND_URL}/auth-success.html?token={session_token}&provider=slack")
    team = token_data.get("team", {})

    await _save_integration(
    user_id,
    "slack",
    token_data,
    {
        "team_id": team.get("id"),
        "team_name": team.get("name"),
    },
)

    session_token = create_session_token(user_id, email)

    return RedirectResponse(
    f"{settings.FRONTEND_URL}/auth-success.html?token={session_token}&provider=slack"
)

# --------------------------------------------------------------------------
# Atlassian (Jira + Confluence)
# --------------------------------------------------------------------------
# NOTE: Jira/Confluence OAuth is handled by app/routers/jira_auth.py
# (mounted at /api/jira/connect and /api/jira/callback), which is the
# route ATLASSIAN_REDIRECT_URI actually points at. It was previously
# duplicated here as dead code and has been removed to avoid confusion --
# see jira_auth.py for the real implementation.


@router.get("/me/integrations")
async def list_integrations(request: Request):
    """Used by the dashboard to show connected/disconnected status chips."""
    from app.core.security import get_current_user  # local import avoids cycle
    raise HTTPException(501, "Use GET /api/integrations instead (see integrations router)")
