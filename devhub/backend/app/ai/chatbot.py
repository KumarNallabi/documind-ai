"""
The DevHub AI assistant.

Uses Claude's tool-use to answer natural language questions such as
"who pushed code today", "what tickets are still open", "summarise
yesterday's Slack activity" by giving the model read-only tools backed
by the unified `events` collection in Mongo -- the very same collection
populated by the GitHub / Slack / Jira / Confluence webhooks. Because every
tool's activity already lives in one normalised schema, the assistant
doesn't need separate integrations of its own; it just queries DevHub.
"""
import json
from datetime import datetime, timedelta, timezone

from anthropic import AsyncAnthropic

from app.core.config import get_settings
from app.core.database import get_db

settings = get_settings()
_client: AsyncAnthropic | None = None


def get_anthropic_client() -> AsyncAnthropic:
    global _client
    if _client is None:
        _client = AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
    return _client


SYSTEM_PROMPT = """You are the DevHub assistant, embedded in a product that unifies \
GitHub, Slack, Jira and Confluence activity into one workspace. Answer questions about \
recent engineering activity (who pushed code, open tickets, recent docs, Slack chatter) \
using the search_events tool. Be concise, use bullet points for lists, mention the \
relevant person and source tool, and never invent activity you haven't retrieved. If the \
tool returns nothing relevant, say so plainly."""

TOOLS = [
    {
        "name": "search_events",
        "description": (
            "Search the unified DevHub activity feed (GitHub, Slack, Jira, Confluence "
            "events) by source tool, event type, free-text match on title, and a time "
            "window. Returns the most recent matching events first."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "source": {
                    "type": "string",
                    "enum": ["github", "slack", "jira", "confluence", "all"],
                    "description": "Which tool to filter by, or 'all'.",
                },
                "text_query": {
                    "type": "string",
                    "description": "Optional free text to match against event titles, e.g. a ticket key or person's name.",
                },
                "hours_back": {
                    "type": "integer",
                    "description": "How many hours back to search. Default 24.",
                },
                "limit": {"type": "integer", "description": "Max number of events to return. Default 15."},
            },
            "required": [],
        },
    }
]

DEFAULT_WORKSPACE = "default"


async def _run_search_events(args: dict, user_id: str) -> list[dict]:
    db = get_db()
    query: dict = {"workspace_id": DEFAULT_WORKSPACE, "user_id": user_id}

    source = args.get("source", "all")
    if source and source != "all":
        query["source"] = source

    hours_back = args.get("hours_back", 24)
    since = datetime.now(timezone.utc) - timedelta(hours=hours_back)
    query["created_at"] = {"$gte": since}

    text_query = args.get("text_query")
    if text_query:
        query["title"] = {"$regex": text_query, "$options": "i"}

    limit = min(args.get("limit", 15), 50)
    cursor = db.events.find(query).sort("created_at", -1).limit(limit)
    results = []
    async for doc in cursor:
        results.append({
            "source": doc["source"],
            "event_type": doc["event_type"],
            "title": doc["title"],
            "actor": doc["actor"],
            "url": doc.get("url"),
            "created_at": doc["created_at"].isoformat() if isinstance(doc["created_at"], datetime) else str(doc["created_at"]),
        })
    return results


async def run_chat(user_id: str, message: str, history: list[dict]) -> str:
    """Runs one turn of the assistant, including any tool-use round trips."""
    client = get_anthropic_client()

    messages = history + [{"role": "user", "content": message}]

    for _ in range(4):  # cap tool-use loops
        response = await client.messages.create(
            model=settings.ANTHROPIC_MODEL,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )

        if response.stop_reason != "tool_use":
            text_parts = [b.text for b in response.content if b.type == "text"]
            return "\n".join(text_parts).strip()

        # Handle tool calls, append results, loop again
        messages.append({"role": "assistant", "content": response.content})
        tool_results = []
        for block in response.content:
            if block.type == "tool_use" and block.name == "search_events":
                results = await _run_search_events(block.input, user_id)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(results),
                })
        messages.append({"role": "user", "content": tool_results})

    return "I wasn't able to finish gathering that information -- try narrowing your question."


async def save_message(user_id: str, role: str, content: str):
    db = get_db()
    await db.chat_messages.insert_one({
        "user_id": user_id,
        "role": role,
        "content": content,
        "created_at": datetime.now(timezone.utc),
    })


async def load_history(user_id: str, limit: int = 20) -> list[dict]:
    db = get_db()
    cursor = db.chat_messages.find({"user_id": user_id}).sort("created_at", -1).limit(limit)
    docs = [doc async for doc in cursor]
    docs.reverse()
    return [{"role": d["role"], "content": d["content"]} for d in docs]
