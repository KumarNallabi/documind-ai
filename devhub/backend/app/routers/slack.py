from fastapi import APIRouter, Depends
from app.services.slack_service import sync_slack
from app.core.security import get_current_user
from app.services import slack_service

router = APIRouter(
    prefix="/api/slack",
    tags=["Slack"]
)


@router.get("/me")
async def slack_me(user=Depends(get_current_user)):
    return await slack_service.slack_me(
        user["user_id"]
    )


@router.get("/channels")
async def get_channels(user=Depends(get_current_user)):
    return await slack_service.get_channels(
        user["user_id"]
    )


@router.get("/messages/{channel_id}")
async def get_messages(
    channel_id: str,
    user=Depends(get_current_user)
):
    return await slack_service.get_messages(
        user["user_id"],
        channel_id
    )
@router.post("/sync")
async def sync(user=Depends(get_current_user)):

    return await sync_slack(
        user["user_id"]
    )