from datetime import datetime

import httpx
from app.core.database import get_db
from app.core.config import get_settings

settings = get_settings()
async def get_github_token(user_id: str):
    db = get_db()

    integration = await db.integrations.find_one({
        "user_id": user_id,
        "provider": "github"
    })

    if not integration:
        return None

    return integration["tokens"]["access_token"]


async def get_user_repositories(user_id: str):
    token = await get_github_token(user_id)

    if not token:
        return []

    async with httpx.AsyncClient() as client:
        response = await client.get(
            "https://api.github.com/user/repos",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json"
            }
        )

    response.raise_for_status()

    repos = response.json()

    return [
        {
            "name": repo["name"],
            "full_name": repo["full_name"],
            "private": repo["private"],
            "owner": repo["owner"]["login"],
        }
        for repo in repos
    ]

async def get_recent_commits(user_id: str, owner: str, repo: str):

    token = await get_github_token(user_id)

    if not token:
        return []

    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/commits",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json"
            },
            params={
                "per_page": 5
            }
        )

    print("=" * 60)
    print(owner, repo)
    print(response.status_code)
    print(response.text[:500])
    print("=" * 60)

    if response.status_code != 200:
        return []

    return response.json()
async def webhook_exists(user_id: str, owner: str, repo: str):
    token = await get_github_token(user_id)

    if not token:
        return False

    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/hooks",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json"
            }
        )

    if response.status_code != 200:
        return False

    hooks = response.json()

    expected_url = f"{settings.BACKEND_URL}/api/webhooks/github"

    for hook in hooks:
        config = hook.get("config", {})
        if config.get("url") == expected_url:
            return True

    return False

async def create_webhook(user_id: str, owner: str, repo: str):
    token = await get_github_token(user_id)

    if not token:
        return False

    webhook_url = f"{settings.BACKEND_URL}/api/webhooks/github"

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"https://api.github.com/repos/{owner}/{repo}/hooks",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json"
            },
            json={
                "name": "web",
                "active": True,
                "events": [
                    "push",
                    "pull_request",
                    "issues",
                    "pull_request_review"
                ],
                "config": {
                    "url": webhook_url,
                    "content_type": "json",
                    "secret": settings.GITHUB_WEBHOOK_SECRET,
                    "insecure_ssl": "0"
                }
            }
        )

    return response.status_code in (200, 201)

async def get_repositories(user_id: str):
    return await get_user_repositories(user_id)
async def sync_repositories(user_id: str):

    db = get_db()

    repos = await get_user_repositories(user_id)
    print("="*60)
    print("Repositories:", len(repos))
    print(repos)
    print("="*60)
    synced = []

    # Remove old GitHub events
    await db.events.delete_many({
        "user_id": user_id,
        "source": "github"
    })

    for repo in repos:

        owner = repo["owner"]
        name = repo["name"]

        success = await create_webhook(
            user_id,
            owner,
            name
        )

        # Save repository
        await db.repositories.update_one(
            {
                "user_id": user_id,
                "full_name": repo["full_name"]
            },
            {
                "$set": {
                    **repo,
                    "webhook_installed": success
                }
            },
            upsert=True
        )

        synced.append({
            "repository": repo["full_name"],
            "webhook_installed": success
        })

        # ----------------------------
        # Fetch Recent Commits
        # ----------------------------

        commits = await get_recent_commits(
            user_id,
            owner,
            name
        )
        print(f"\nRepository : {repo['full_name']}")
        print("Commits:", len(commits))

        for commit in commits:
            print(commit["commit"]["message"])
            await db.events.insert_one({

                "user_id": user_id,

                "workspace_id": "default",

                "source": "github",

                "event_type": "commit",

                "title": commit["commit"]["message"],

                "actor": commit["commit"]["author"]["name"],

                "url": commit["html_url"],

                "created_at": datetime.fromisoformat(
                    commit["commit"]["author"]["date"].replace("Z","+00:00")
                )

            })

        # ----------------------------
        # Pull Requests
        # ----------------------------

        pulls = await get_recent_pulls(
            user_id,
            owner,
            name
        )

        for pr in pulls:

            result = await db.events.insert_one({
                "user_id": user_id,
                "workspace_id": "default",
                "source": "github",
                "event_type": "pull_request",
                "title": f"PR #{pr['number']} - {pr['title']}",
                "actor": pr["user"]["login"],
                "url": pr["html_url"],
                "repository": repo["full_name"],
                "extra": {
                    "state": pr["state"],
                    "merged": pr.get("merged_at") is not None
                },
                "created_at": datetime.fromisoformat(
                    pr["created_at"].replace("Z", "+00:00")
                )
            })

            print("Inserted PR:", result.inserted_id)

        # ----------------------------
        # Issues
        # ----------------------------

        issues = await get_recent_issues(
            user_id,
            owner,
            name
        )

        for issue in issues:

            if "pull_request" in issue:
                continue

            result = await db.events.insert_one({
                "user_id": user_id,
                "workspace_id": "default",
                "source": "github",
                "event_type": "issue",
                "title": f"Issue #{issue['number']} - {issue['title']}",
                "actor": issue["user"]["login"],
                "url": issue["html_url"],
                "repository": repo["full_name"],
                "extra": {
                    "state": issue["state"]
                },
                "created_at": datetime.fromisoformat(
                    issue["created_at"].replace("Z", "+00:00")
                )
            })

            print("Inserted Issue:", result.inserted_id)

async def get_recent_pulls(user_id: str, owner: str, repo: str):

    token = await get_github_token(user_id)

    if not token:
        return []

    async with httpx.AsyncClient() as client:

        response = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/pulls",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json"
            },
            params={
                "state": "all",
                "per_page": 5
            }
        )

    if response.status_code != 200:
        return []

    return response.json()
async def get_recent_issues(user_id: str, owner: str, repo: str):

    token = await get_github_token(user_id)

    if not token:
        return []

    async with httpx.AsyncClient() as client:

        response = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/issues",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json"
            },
            params={
                "state": "all",
                "per_page": 5
            }
        )

    if response.status_code != 200:
        return []

    return response.json()