from fastapi import APIRouter
from app.core.database import get_db

router = APIRouter(prefix="/api/debug", tags=["Debug"])

@router.get("/integrations")
async def integrations():

    db = get_db()

    docs = []

    async for d in db.integrations.find():

        d["_id"] = str(d["_id"])

        docs.append({
            "_id": d["_id"],
            "user_id": d["user_id"],
            "provider": d["provider"]
        })

    return docs 