import logging
from datetime import datetime

import httpx

from app.core.database import get_db
from app.services.jira_service import (
    get_jira_integration,
    get_valid_access_token,
    refresh_access_token,
)

logger = logging.getLogger(__name__)


# ==========================================================
# Get Recent Pages (Confluence REST API v1 - content/search)
# ==========================================================

async def get_pages(user_id: str):
    """Fetch the most recently updated Confluence pages for the user's
    connected Atlassian site. Reuses the same 'atlassian' integration
    record and access token that Jira uses -- Jira and Confluence share
    one OAuth app / one Atlassian site.

    Uses the v1 API (/wiki/rest/api/content/search) because our OAuth app
    is registered with Classic scopes:
      - read:confluence-content.all
      - read:confluence-space.summary
      - search:confluence   <-- required specifically for the CQL search
                                 endpoint; content.all alone is not enough.
    """

    integration = await get_jira_integration(user_id)

    if not integration:
        return []

    token = await get_valid_access_token(user_id)

    if not token:
        return []

    cloud_id = integration["meta"]["cloud_id"]

    params = {
        "cql": "type=page order by lastmodified desc",
        "limit": 25,
        "expand": "version,space,history",
    }

    async def _call(tok: str):
        async with httpx.AsyncClient(timeout=20) as client:
            return await client.get(
                f"https://api.atlassian.com/ex/confluence/{cloud_id}/wiki/rest/api/content/search",
                headers={
                    "Authorization": f"Bearer {tok}",
                    "Accept": "application/json",
                },
                params=params,
            )

    response = await _call(token)

    if response.status_code == 401:
        token = await refresh_access_token(user_id)

        if not token:
            return []

        response = await _call(token)

    if response.status_code != 200:
        logger.warning(
            "Confluence content search failed (%s): %s",
            response.status_code, response.text,
        )
        return []

    return response.json().get("results", [])


# ==========================================================
# Sync Confluence
# ==========================================================

async def sync_confluence(user_id: str):
    db = get_db()

    integration = await get_jira_integration(user_id)

    if not integration:
        return {"message": "No Confluence integration found", "pages": 0}

    site_url = integration["meta"]["site_url"]

    pages = await get_pages(user_id)

    await db.events.delete_many({
        "user_id": user_id,
        "source": "confluence",
    })

    inserted = 0

    for page in pages:
        version = page.get("version", {}) or {}
        author = version.get("by", {}) or {}
        actor = author.get("displayName", "Someone")

        when = version.get("when")
        if when:
            try:
                created_at = datetime.fromisoformat(when.replace("Z", "+00:00"))
            except ValueError:
                created_at = datetime.utcnow()
        else:
            created_at = datetime.utcnow()

        links = page.get("_links", {}) or {}
        webui = links.get("webui", "")
        url = f"{site_url}/wiki{webui}" if webui else site_url

        is_new = version.get("number", 1) == 1

        title = page.get("title", "a page")

        await db.events.insert_one({
            "user_id": user_id,
            "workspace_id": "default",
            "source": "confluence",
            "event_type": "page_created" if is_new else "page_updated",
            "title": f'{actor} {"created" if is_new else "updated"} "{title}"',
            "actor": actor,
            "url": url,
            "extra": {"space": (page.get("space") or {}).get("key")},
            "created_at": created_at,
        })
        inserted += 1

    logger.info("Confluence sync complete for user %s: %d pages", user_id, inserted)

    return {"message": "Confluence sync completed", "page_count": inserted}