"""
Lets the dashboard query which tools are connected for the logged-in user,
and disconnect any one of them independently (revokes locally; the provider
token is simply deleted -- user can also revoke from the tool's own settings).
"""
from fastapi import APIRouter, Depends

from app.core.database import get_db
from app.core.security import get_current_user

router = APIRouter(prefix="/api/integrations", tags=["integrations"])

PROVIDERS = ["github", "slack", "atlassian"]  # atlassian covers jira + confluence


@router.get("")
async def get_integrations(user=Depends(get_current_user)):
    db = get_db()
    cursor = db.integrations.find({"user_id": user["user_id"]})
    connected = {doc["provider"]: doc["meta"] async for doc in cursor}

    return {
        "github": {"connected": "github" in connected, "meta": connected.get("github")},
        "slack": {"connected": "slack" in connected, "meta": connected.get("slack")},
        "jira": {"connected": "atlassian" in connected, "meta": connected.get("atlassian")},
        "confluence": {"connected": "atlassian" in connected, "meta": connected.get("atlassian")},
    }


@router.delete("/{provider}")
async def disconnect_integration(provider: str, user=Depends(get_current_user)):
    db = get_db()
    lookup = "atlassian" if provider in ("jira", "confluence") else provider
    await db.integrations.delete_one({"user_id": user["user_id"], "provider": lookup})
    return {"status": "disconnected", "provider": provider}
