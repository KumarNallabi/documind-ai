import httpx

from app.core.database import get_db


async def get_slack_token(user_id: str):

    db = get_db()

    integration = await db.integrations.find_one({
        "user_id": user_id,
        "provider": "slack"
    })

    if not integration:
        return None

    return integration["tokens"]["access_token"]
async def get_channels(user_id: str):

    token = await get_slack_token(user_id)

    if not token:
        return []

    async with httpx.AsyncClient() as client:

        response = await client.get(
            "https://slack.com/api/conversations.list",
            headers={
                "Authorization": f"Bearer {token}"
            }
        )

    if response.status_code != 200:
        return []

    data = response.json()

    return data.get("channels", [])
async def get_channel_messages(user_id, channel_id):

    token = await get_slack_token(user_id)

    if not token:
        return []

    async with httpx.AsyncClient() as client:

        response = await client.get(
            "https://slack.com/api/conversations.history",
            headers={
                "Authorization": f"Bearer {token}"
            },
            params={
                "channel": channel_id,
                "limit": 20
            }
        )

    if response.status_code != 200:
        return []

    return response.json().get("messages", [])
from datetime import datetime, timezone

from datetime import datetime, timezone

async def sync_slack(user_id: str):

    db = get_db()

    channels = await get_channels(user_id)

    synced = []

    # Remove old Slack events
    await db.events.delete_many({
        "user_id": user_id,
        "source": "slack"
    })

    for channel in channels:

        channel_id = channel["id"]
        channel_name = channel["name"]

        messages = await get_channel_messages(
            user_id,
            channel_id
        )

        print("=" * 60)
        print(channel_name)
        print("Messages:", len(messages))
        print("=" * 60)

        for msg in messages:

            if "text" not in msg:
                continue

            # -----------------------------
            # Get Slack User Name
            # -----------------------------
            slack_user = msg.get("user")

            actor = "Unknown"

            if slack_user:

                user = await get_user_info(
                    user_id,
                    slack_user
                )

                if user:

                    actor = (
                        user["profile"].get("display_name")
                        or user.get("real_name")
                        or user["name"]
                    )

            # -----------------------------
            # Replace <@USER_ID> with Name
            # -----------------------------
            text = msg.get("text", "")

            if slack_user:
                text = text.replace(
                    f"<@{slack_user}>",
                    actor
                )

            # -----------------------------
            # Save Event
            # -----------------------------
            result = await db.events.insert_one({

                "user_id": user_id,

                "workspace_id": "default",

                "source": "slack",

                "event_type": "message",

                "title": text,

                "actor": actor,

                "channel": channel_name,

                "created_at": datetime.fromtimestamp(
                    float(msg["ts"]),
                    tz=timezone.utc
                )

            })

            print("Inserted Slack Event:", result.inserted_id)

        synced.append(channel_name)

    return {

        "message": "Slack sync completed",

        "channels": synced

    }
async def get_user_info(user_id: str, slack_user_id: str):

    token = await get_slack_token(user_id)

    if not token:
        return None

    async with httpx.AsyncClient() as client:

        response = await client.get(
            "https://slack.com/api/users.info",
            headers={
                "Authorization": f"Bearer {token}"
            },
            params={
                "user": slack_user_id
            }
        )

    if response.status_code != 200:
        return None

    data = response.json()

    if not data.get("ok"):
        return None

    return data["user"]