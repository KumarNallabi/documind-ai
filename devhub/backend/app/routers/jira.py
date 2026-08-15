import logging
 
from fastapi import APIRouter, Depends, HTTPException
 
from app.core.security import get_current_user
from app.services.jira_service import (
    get_projects,
    sync_jira
)
 
router = APIRouter(
    prefix="/api/jira",
    tags=["Jira"]
)
 
logger = logging.getLogger(__name__)
 
 
@router.get("/projects")
async def projects(user=Depends(get_current_user)):
    try:
        return await get_projects(user["user_id"])
    except Exception:
        logger.exception("Failed to fetch Jira projects for user %s", user["user_id"])
        raise HTTPException(status_code=502, detail="Failed to fetch Jira projects")
 
 
@router.post("/sync")
async def sync(user=Depends(get_current_user)):
    try:
        return await sync_jira(user["user_id"])
    except Exception:
        logger.exception("Failed to sync Jira for user %s", user["user_id"])
        raise HTTPException(status_code=502, detail="Failed to sync Jira data")