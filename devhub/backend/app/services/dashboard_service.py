async def sync_repositories(user_id: str):

    db = get_db()

    repos = await get_user_repositories(user_id)

    synced = []

    for repo in repos:

        success = await create_webhook(
            user_id,
            repo["owner"],
            repo["name"]
        )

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

    return {
        "message": "Repository sync completed",
        "repositories": synced
    }