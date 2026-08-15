import logging
import secrets
from datetime import datetime, timedelta, timezone

import httpx

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import RedirectResponse

from app.core.security import decode_session_token, create_session_token
from app.core.database import get_db
from app.core.config import get_settings
router = APIRouter(
    prefix="/api/jira",
    tags=["Jira Auth"]
)

logger = logging.getLogger(__name__)
settings = get_settings()

ATLASSIAN_AUTHORIZE_URL = "https://auth.atlassian.com/authorize"
ATLASSIAN_TOKEN_URL = "https://auth.atlassian.com/oauth/token"
ATLASSIAN_ACCESSIBLE_RESOURCES_URL = (
    "https://api.atlassian.com/oauth/token/accessible-resources"
)

JIRA_SCOPES = (
    "read:jira-work "
    "read:jira-user "
    "read:confluence-content.all "
    "read:confluence-space.summary "
    "search:confluence "
    "offline_access"
)

# ==========================================================
# OAuth State Helper
# ==========================================================

# async def save_oauth_state(state: str, user_id: str):
#     db = get_db()

#     await db.oauth_states.insert_one(
#         {
#             "state": state,
#             "user_id": user_id,
#             "provider": "jira",
#             "created_at": datetime.now(timezone.utc),
#             "expires_at": datetime.now(timezone.utc)
#             + timedelta(minutes=10),
#         }
#     )
async def save_oauth_state(state: str, user_id: str):
    db = get_db()

    print("=" * 60)
    print("Saving OAuth State")
    print("Database:", settings.MONGO_DB_NAME)
    print("State:", state)
    print("User:", user_id)

    result = await db.oauth_states.insert_one({
        "state": state,
        "user_id": user_id,
        "provider": "jira",
        "created_at": datetime.now(timezone.utc),
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=10),
    })

    print("Inserted ID:", result.inserted_id)

    doc = await db.oauth_states.find_one({"state": state})
    print("Saved document:", doc)
    print("=" * 60)

# ==========================================================
# Step 1: Redirect user to Atlassian consent screen
# ==========================================================
@router.get("/connect")
async def connect(token: str = Query(...)):

    payload = decode_session_token(token)

    user_id = payload["sub"]

    # Generate OAuth state
    state = secrets.token_urlsafe(32)

    print("=" * 60)
    print("Generated State :", state)
    print("User ID         :", user_id)
    print("=" * 60)

    # Save state
    await save_oauth_state(
        state,
        user_id
    )

    params = {
        "audience": "api.atlassian.com",
        "client_id": settings.ATLASSIAN_CLIENT_ID,
        "scope": JIRA_SCOPES,
        "redirect_uri": settings.ATLASSIAN_REDIRECT_URI,
        "state": state,
        "response_type": "code",
        "prompt": "consent",
    }

    query = "&".join(
        f"{k}={httpx.QueryParams({k: v})[k]}"
        for k, v in params.items()
    )

    auth_url = f"{ATLASSIAN_AUTHORIZE_URL}?{query}"

    return RedirectResponse(auth_url)
 
#     params = {
#         "audience": "api.atlassian.com",
#         "client_id": settings.ATLASSIAN_CLIENT_ID,
#         "scope": JIRA_SCOPES,
#         "redirect_uri": settings.ATLASSIAN_REDIRECT_URI,
#         "state": state,
#         "response_type": "code",
#         "prompt": "consent",
#     }

#     query = "&".join(
#         f"{k}={httpx.QueryParams({k: v})[k]}"
#         for k, v in params.items()
#     )

#     auth_url = f"{ATLASSIAN_AUTHORIZE_URL}?{query}"

#     return RedirectResponse(auth_url)


# ==========================================================
# DEV ONLY
# ==========================================================

# ==========================================================
# Step 2: Atlassian redirects back here with ?code=&state=
# ==========================================================

@router.get("/callback")
async def callback(request: Request):

    code = request.query_params.get("code")
    state = request.query_params.get("state")
    error = request.query_params.get("error")

    if error:
        logger.warning(
            "Atlassian OAuth returned an error: %s",
            error
        )
        raise HTTPException(
            status_code=400,
            detail=f"Atlassian authorization failed: {error}"
        )

    if not code or not state:
        raise HTTPException(
            status_code=400,
            detail="Missing code or state in callback"
        )

    db = get_db()

    print("=" * 60)
    print("Received State :", state)
    print("=" * 60)

    record = await db.oauth_states.find_one(
        {
            "state": state,
            "provider": "jira"
        }
    )

    if not record:
        logger.warning("Invalid or expired OAuth state")
        raise HTTPException(
            status_code=400,
            detail="Invalid or expired OAuth state"
        )

    user_id = record["user_id"]

    # Delete state immediately to prevent replay attacks
    await db.oauth_states.delete_one(
        {
            "state": state
        }
    )

    # ==========================================================
    # Exchange authorization code for access token
    # ==========================================================

    try:

        async with httpx.AsyncClient(timeout=15.0) as client:

            token_response = await client.post(
                ATLASSIAN_TOKEN_URL,
                json={
                    "grant_type": "authorization_code",
                    "client_id": settings.ATLASSIAN_CLIENT_ID,
                    "client_secret": settings.ATLASSIAN_CLIENT_SECRET,
                    "code": code,
                    "redirect_uri": settings.ATLASSIAN_REDIRECT_URI,
                }
            )

    except httpx.RequestError as exc:

        logger.exception(exc)

        raise HTTPException(
            status_code=502,
            detail="Unable to contact Atlassian"
        )

    if token_response.status_code != 200:

        logger.error(token_response.text)

        raise HTTPException(
            status_code=400,
            detail="Failed to exchange authorization code"
        )

    token_data = token_response.json()

    access_token = token_data["access_token"]
    refresh_token = token_data.get("refresh_token")
    expires_in = token_data.get("expires_in")

    # ==========================================================
    # Fetch Accessible Jira Site
    # ==========================================================

    try:

        async with httpx.AsyncClient(timeout=15.0) as client:

            resource_response = await client.get(
                ATLASSIAN_ACCESSIBLE_RESOURCES_URL,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/json",
                },
            )

    except httpx.RequestError as exc:

        logger.exception(exc)

        raise HTTPException(
            status_code=502,
            detail="Unable to fetch Jira sites"
        )

    if resource_response.status_code != 200:

        logger.error(resource_response.text)

        raise HTTPException(
            status_code=400,
            detail="Unable to fetch Jira sites"
        )

    resources = resource_response.json()

    if len(resources) == 0:

        raise HTTPException(
            status_code=400,
            detail="No Jira Cloud sites found."
        )

    site = resources[0]

    cloud_id = site["id"]
    site_url = site["url"]

    # ==========================================================
    # Save Integration
    # ==========================================================

    await db.integrations.update_one(
        {
            "user_id": user_id,
            "provider": "atlassian",
        },
        {
            "$set": {
                "user_id": user_id,
                "provider": "atlassian",
                "tokens": {
                    "access_token": access_token,
                    "refresh_token": refresh_token,
                    "expires_in": expires_in,
                },
                "meta": {
                    "cloud_id": cloud_id,
                    "site_url": site_url,
                },
                "connected_at": datetime.now(timezone.utc)
            }
        },
        upsert=True
    )

    logger.info(
        "Jira connected successfully for user %s",
        user_id
    )

    # Look up the user's email so we can mint a fresh session token. Users
    # created via different flows (dev login, register, GitHub/Slack OAuth)
    # store their id under different key names, so check both.
    user_doc = await db.users.find_one(
        {"$or": [{"_id": user_id}, {"user_id": user_id}]}
    )
    email = user_doc["email"] if user_doc else ""

    session_token = create_session_token(user_id, email)

    return RedirectResponse(
        f"{settings.FRONTEND_URL}/auth-success.html"
        f"?token={session_token}&provider=jira"
    )