import json
import logging
import os

from groq import Groq

from app.core.database import get_db

logger = logging.getLogger(__name__)

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
MODEL = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")

SYSTEM_PROMPT = (
    "You are DevHub's assistant. You can answer questions about the user's "
    "GitHub pushes, Slack messages, Jira tickets, and Confluence pages by "
    "calling search_events. Ground every factual claim in the tool's "
    "results -- never guess at data you haven't retrieved."
)

# ==========================================================
# Tool schema (OpenAI/Groq function-calling format)
# ==========================================================
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_events",
            "description": (
                "Search the unified events collection (GitHub, Slack, Jira, "
                "Confluence). Returns matching events sorted by recency."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "source": {
                        "type": "string",
                        "enum": ["github", "slack", "jira", "confluence"],
                        "description": "Restrict results to one tool. Omit to search all.",
                    },
                    "query": {
                        "type": "string",
                        "description": "Free-text search against event titles.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Max number of events to return (default 20).",
                    },
                },
                "required": [],
            },
        },
    }
]


async def _search_events(user_id: str, source: str | None, query: str | None, limit: int = 20):
    db = get_db()
    filt: dict = {"user_id": user_id}
    if source:
        filt["source"] = source
    if query:
        filt["title"] = {"$regex": query, "$options": "i"}

    cursor = db.events.find(filt).sort("created_at", -1).limit(limit)
    results = await cursor.to_list(length=limit)

    # Convert ObjectId / datetime to strings for JSON serialization
    for r in results:
        r["_id"] = str(r["_id"])
        if "created_at" in r and hasattr(r["created_at"], "isoformat"):
            r["created_at"] = r["created_at"].isoformat()

    return results


async def chat(user_id: str, user_message: str, history: list | None = None) -> str:
    """Run one turn of the assistant, handling tool calls in a loop."""

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": user_message})

    # Groq/OpenAI-style tool-use loop: keep calling the model until it
    # stops requesting tools and returns a plain text answer.
    for _ in range(5):  # safety cap on tool-call round trips
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            max_tokens=1000,
        )

        choice = response.choices[0]
        message = choice.message

        if not message.tool_calls:
            # Plain text answer -- we're done.
            return message.content or ""

        # Model wants to call one or more tools. Append its request,
        # then append one "tool" message per tool_call with the result.
        messages.append({
            "role": "assistant",
            "content": message.content,
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in message.tool_calls
            ],
        })

        for tc in message.tool_calls:
            if tc.function.name == "search_events":
                args = json.loads(tc.function.arguments or "{}")
                results = await _search_events(
                    user_id=user_id,
                    source=args.get("source"),
                    query=args.get("query"),
                    limit=args.get("limit", 20),
                )
                tool_output = json.dumps(results)
            else:
                tool_output = json.dumps({"error": f"Unknown tool {tc.function.name}"})

            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": tool_output,
            })

    logger.warning("Tool-call loop exceeded max iterations for user %s", user_id)
    return "Sorry, I'm having trouble putting that answer together right now."