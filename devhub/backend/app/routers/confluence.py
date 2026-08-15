import logging

from fastapi import APIRouter, Depends, HTTPException

from app.core.security import get_current_user
from app.services.confluence_service import (
    get_pages,
    sync_confluence,
)

router = APIRouter(
    prefix="/api/confluence",
    tags=["Confluence"]
)

logger = logging.getLogger(__name__)


@router.get("/pages")
async def pages(user=Depends(get_current_user)):
    try:
        return await get_pages(user["user_id"])
    except Exception:
        logger.exception("Failed to fetch Confluence pages for user %s", user["user_id"])
        raise HTTPException(status_code=502, detail="Failed to fetch Confluence pages")


@router.post("/sync")
async def sync(user=Depends(get_current_user)):
    try:
        return await sync_confluence(user["user_id"])
    except Exception:
        logger.exception("Failed to sync Confluence for user %s", user["user_id"])
        raise HTTPException(status_code=502, detail="Failed to sync Confluence data")
