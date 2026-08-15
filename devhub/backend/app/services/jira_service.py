import logging
import httpx
from datetime import datetime

from app.core.database import get_db
from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


# ==========================================================
# Get Jira Integration
# ==========================================================

async def get_jira_integration(user_id: str):

    db = get_db()

    integration = await db.integrations.find_one({
        "user_id": user_id,
        "provider": "atlassian"
    })

    if integration:
        print("=" * 60)
        print("JIRA INTEGRATION FOUND")
        print("User:", user_id)
        print("Cloud ID:", integration["meta"]["cloud_id"])
        print("Site:", integration["meta"]["site_url"])
        print("=" * 60)
    else:
        print("=" * 60)
        print("NO JIRA INTEGRATION")
        print("User:", user_id)
        print("=" * 60)

    return integration


# ==========================================================
# Refresh Token
# ==========================================================

async def refresh_access_token(user_id: str):

    db = get_db()

    integration = await get_jira_integration(user_id)

    if not integration:
        return None

    refresh_token = integration["tokens"]["refresh_token"]

    async with httpx.AsyncClient(timeout=20) as client:

        response = await client.post(
            "https://auth.atlassian.com/oauth/token",
            json={
                "grant_type": "refresh_token",
                "client_id": settings.ATLASSIAN_CLIENT_ID,
                "client_secret": settings.ATLASSIAN_CLIENT_SECRET,
                "refresh_token": refresh_token
            }
        )

    print("=" * 60)
    print("TOKEN REFRESH")
    print("Status:", response.status_code)
    print(response.text)
    print("=" * 60)

    if response.status_code != 200:
        return None

    token_data = response.json()

    await db.integrations.update_one(
        {
            "_id": integration["_id"]
        },
        {
            "$set": {
                "tokens.access_token": token_data["access_token"],
                "tokens.refresh_token": token_data["refresh_token"],
                "tokens.expires_in": token_data["expires_in"]
            }
        }
    )

    return token_data["access_token"]


# ==========================================================
# Get Valid Access Token
# ==========================================================

async def get_valid_access_token(user_id: str):

    integration = await get_jira_integration(user_id)

    if not integration:
        return None

    return integration["tokens"]["access_token"]


# ==========================================================
# Get Projects
# ==========================================================

async def get_projects(user_id: str):

    integration = await get_jira_integration(user_id)

    if not integration:
        return []

    token = await get_valid_access_token(user_id)

    if not token:
        return []

    cloud_id = integration["meta"]["cloud_id"]

    print("=" * 60)
    print("FETCHING PROJECTS")
    print("Cloud ID :", cloud_id)
    print("Site     :", integration["meta"]["site_url"])
    print("=" * 60)

    async with httpx.AsyncClient(timeout=20) as client:

        response = await client.get(
            f"https://api.atlassian.com/ex/jira/{cloud_id}/rest/api/3/project/search",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json"
            }
        )

    print("=" * 60)
    print("PROJECT API")
    print("Status :", response.status_code)
    print(response.text)
    print("=" * 60)

    # Token expired
    if response.status_code == 401:

        print("Refreshing Access Token...")

        token = await refresh_access_token(user_id)

        if not token:
            return []

        async with httpx.AsyncClient(timeout=20) as client:

            response = await client.get(
                f"https://api.atlassian.com/ex/jira/{cloud_id}/rest/api/3/project/search",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/json"
                }
            )

    if response.status_code != 200:
        return []

    projects = response.json()

    print("=" * 60)
    print("RAW PROJECT RESPONSE")
    print(projects)
    print("=" * 60)

    if isinstance(projects, dict):
        return projects.get("values", [])

    if isinstance(projects, list):
        return projects

    return []
# ==========================================================
# Get Issues
# ==========================================================

async def get_issues(user_id: str, project_key: str):

    integration = await get_jira_integration(user_id)

    if not integration:
        return []

    token = await get_valid_access_token(user_id)

    if not token:
        return []

    cloud_id = integration["meta"]["cloud_id"]

    payload = {
        "jql": f"project={project_key} ORDER BY created DESC",
        "maxResults": 100,
        "fields": [
            "summary",
            "status",
            "priority",
            "assignee",
            "reporter",
            "creator",
            "created",
            "updated"
        ]
    }

    print("=" * 60)
    print("FETCHING ISSUES")
    print("Project :", project_key)
    print("=" * 60)

    async with httpx.AsyncClient(timeout=20) as client:

        response = await client.post(
            f"https://api.atlassian.com/ex/jira/{cloud_id}/rest/api/3/search/jql",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
                "Content-Type": "application/json"
            },
            json=payload
        )

    print("=" * 60)
    print("ISSUE API")
    print("Status :", response.status_code)
    print(response.text)
    print("=" * 60)

    # Token expired
    if response.status_code == 401:

        print("Refreshing Jira Token...")

        token = await refresh_access_token(user_id)

        if not token:
            return []

        async with httpx.AsyncClient(timeout=20) as client:

            response = await client.post(
                f"https://api.atlassian.com/ex/jira/{cloud_id}/rest/api/3/search/jql",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/json",
                    "Content-Type": "application/json"
                },
                json=payload
            )

    if response.status_code != 200:
        return []

    data = response.json()

    print("=" * 60)
    print("RAW ISSUE RESPONSE")
    print(data)
    print("=" * 60)

    issues = data.get("issues", [])

    print("=" * 60)
    print("PROJECT :", project_key)
    print("TOTAL ISSUES :", len(issues))
    print("=" * 60)

    return issues
# ==========================================================
# Sync Jira
# ==========================================================

async def sync_jira(user_id: str):

    db = get_db()

    integration = await get_jira_integration(user_id)

    if not integration:

        print("=" * 60)
        print("NO JIRA INTEGRATION FOUND")
        print("User :", user_id)
        print("=" * 60)

        return {
            "message": "No Jira integration found",
            "projects": []
        }

    site_url = integration["meta"]["site_url"]

    projects = await get_projects(user_id)

    print("=" * 60)
    print("PROJECTS FOUND :", len(projects))
    print("=" * 60)

    # Remove old Jira events
    await db.events.delete_many({
        "user_id": user_id,
        "source": "jira"
    })

    synced_projects = []

    total_issues = 0

    for project in projects:

        project_key = project.get("key")
        project_name = project.get("name")

        print("=" * 60)
        print("SYNCING PROJECT")
        print("Name :", project_name)
        print("Key  :", project_key)
        print("=" * 60)

        issues = await get_issues(
            user_id,
            project_key
        )

        print(f"Issues Found : {len(issues)}")

        total_issues += len(issues)

        for issue in issues:

            fields = issue.get("fields", {})

            assignee = fields.get("assignee")

            status = ""

            if fields.get("status"):
                status = fields["status"].get("name", "")

            priority = ""

            if fields.get("priority"):
                priority = fields["priority"].get("name", "")

            created = fields.get("created")

            if created:
                created_at = datetime.fromisoformat(
                    created.replace("Z", "+00:00")
                )
            else:
                created_at = datetime.utcnow()

            await db.events.insert_one({

                "user_id": user_id,

                "workspace_id": "default",

                "source": "jira",

                "event_type": "issue",

                "title": f'{issue.get("key")} : {fields.get("summary")}',

                "actor": (
                    assignee["displayName"]
                    if assignee
                    else "Unassigned"
                ),

                "status": status,

                "priority": priority,

                "url": f'{site_url}/browse/{issue.get("key")}',

                "created_at": created_at

            })

        synced_projects.append(project_name)

    print("=" * 60)
    print("JIRA SYNC COMPLETED")
    print("Projects :", len(synced_projects))
    print("Issues   :", total_issues)
    print("=" * 60)

    return {
        "message": "Jira sync completed",
        "projects": synced_projects,
        "project_count": len(synced_projects),
        "issue_count": total_issues
    }