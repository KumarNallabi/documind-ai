"""Read-side API for the unified activity timeline, plus the WebSocket
endpoint the dashboard uses to receive events in real time."""
from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect

from app.core.database import get_db
from app.core.event_bus import event_bus
from app.core.security import get_current_user, decode_session_token

router = APIRouter(prefix="/api/events", tags=["events"])

DEFAULT_WORKSPACE = "default"


@router.get("")
async def list_events(
    source: str | None = Query(default=None, description="github | slack | jira | confluence"),
    limit: int = Query(default=50, le=200),
    user=Depends(get_current_user),
):
    db = get_db()
    query: dict = {"workspace_id": DEFAULT_WORKSPACE, "user_id": user["user_id"]}
    if source:
        query["source"] = source
    cursor = db.events.find(query).sort("created_at", -1).limit(limit)
    events = [doc async for doc in cursor]
    for e in events:
        e["_id"] = str(e["_id"])
    return {"events": events}


@router.get("/stats")
async def event_stats(user=Depends(get_current_user)):
    db = get_db()
    pipeline = [
        {"$match": {"workspace_id": DEFAULT_WORKSPACE, "user_id": user["user_id"]}},
        {"$group": {"_id": "$source", "count": {"$sum": 1}}},
    ]
    counts = {doc["_id"]: doc["count"] async for doc in db.events.aggregate(pipeline)}
    return {
        "github": counts.get("github", 0),
        "slack": counts.get("slack", 0),
        "jira": counts.get("jira", 0),
        "confluence": counts.get("confluence", 0),
    }


@router.websocket("/ws")
async def events_ws(websocket: WebSocket, token: str | None = Query(default=None)):
    user_id = None
    if token:
        try:
            user_id = decode_session_token(token)["sub"]
        except Exception:
            user_id = None

    if not user_id:
        # 4401: unauthenticated -- mirrors the 401 the REST endpoints use
        await websocket.close(code=4401)
        return

    workspace_id = DEFAULT_WORKSPACE
    await event_bus.connect(workspace_id, websocket, user_id)
    try:
        while True:
            await websocket.receive_text()  # keep-alive / ignore inbound
    except WebSocketDisconnect:
        await event_bus.disconnect(workspace_id, websocket)
