"""Confluence webhook normalisation into DevHub events.

Configure under Confluence Admin -> Webhooks, pointing at
POST /api/webhooks/confluence, listening for: page_created, page_updated,
comment_created.
"""
from app.core.event_bus import normalise_event


def normalise_confluence_event(payload: dict, workspace_id: str, user_id: str | None = None) -> dict | None:
    event_type = payload.get("event") or payload.get("webhookEvent", "")
    page = payload.get("page", {})
    title = page.get("title", "a page")
    actor = (payload.get("userAccountId") or payload.get("user", {}).get("displayName") or "someone")
    url = page.get("self") or page.get("tinyui")

    if "page_created" in event_type or event_type == "page_created":
        return normalise_event(
            source="confluence", event_type="page_created",
            title=f"{actor} created page \"{title}\"",
            actor=actor, workspace_id=workspace_id, user_id=user_id, url=url,
            extra={"space": page.get("spaceKey")},
        )

    if "page_updated" in event_type:
        return normalise_event(
            source="confluence", event_type="page_updated",
            title=f"{actor} updated page \"{title}\"",
            actor=actor, workspace_id=workspace_id, user_id=user_id, url=url,
            extra={"space": page.get("spaceKey")},
        )

    if "comment_created" in event_type:
        return normalise_event(
            source="confluence", event_type="page_comment",
            title=f"{actor} commented on \"{title}\"",
            actor=actor, workspace_id=workspace_id, user_id=user_id, url=url,
            extra={"space": page.get("spaceKey")},
        )

    return None
