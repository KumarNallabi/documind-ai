"""
MongoDB connection handling via Motor (async driver).
Mongo replaces the need for a separate relational schema and is used
to store: users, oauth tokens, normalised events, jira/confluence/github
caches, and chat history.
"""
from motor.motor_asyncio import AsyncIOMotorClient
from app.core.config import get_settings

settings = get_settings()

_client: AsyncIOMotorClient | None = None


def get_client() -> AsyncIOMotorClient:
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(settings.MONGO_URI)
    return _client


def get_db():
    return get_client()[settings.MONGO_DB_NAME]


async def ensure_indexes():
    db = get_db()

    await db.users.create_index("email", unique=True)

    await db.integrations.create_index(
        [("user_id", 1), ("provider", 1)],
        unique=True
    )

    await db.events.create_index(
        [("workspace_id", 1), ("created_at", -1)]
    )

    await db.events.create_index("source")

    await db.chat_messages.create_index(
        [("user_id", 1), ("created_at", 1)]
    )

    await db.repositories.create_index(
        [("user_id", 1), ("full_name", 1)],
        unique=True
    )

    # NEW
    await db.oauth_states.create_index("state", unique=True)

    await db.oauth_states.create_index(
        "expires_at",
        expireAfterSeconds=0
    )