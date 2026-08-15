from fastapi import APIRouter, Depends
from app.services import github_service
from app.core.security import get_current_user
from app.services import github_service

router = APIRouter(
    prefix="/api/github",
    tags=["GitHub"]
)


@router.get("/repos")
async def get_repositories(user=Depends(get_current_user)):
    return await github_service.get_repositories(
        user["user_id"]
    )


@router.post("/sync")
async def sync(user=Depends(get_current_user)):
    return await github_service.sync_repositories(
        user["user_id"]
    )