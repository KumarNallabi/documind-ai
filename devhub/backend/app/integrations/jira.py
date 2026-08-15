"""Jira webhook normalisation into DevHub events.

Configure these under your Jira project's System -> WebHooks settings,
pointing at POST /api/webhooks/jira, listening for:
  jira:issue_created, jira:issue_updated, jira:issue_deleted, comment_created
"""
from app.core.event_bus import normalise_event


def normalise_jira_event(payload: dict, workspace_id: str, user_id: str | None = None) -> dict | None:
    webhook_event = payload.get("webhookEvent", "")
    issue = payload.get("issue", {})
    fields = issue.get("fields", {}) if issue else {}
    user = payload.get("user", {}).get("displayName", "someone")
    key = issue.get("key", "TICKET")
    summary = fields.get("summary", "")
    status_name = (fields.get("status") or {}).get("name")
    base_url = payload.get("issue", {}).get("self", "").split("/rest/")[0]

    if webhook_event == "jira:issue_created":
        return normalise_event(
            source="jira", event_type="ticket_created",
            title=f"{user} created {key}: {summary}",
            actor=user, workspace_id=workspace_id, user_id=user_id,
            url=f"{base_url}/browse/{key}" if base_url else None,
            extra={"key": key, "status": status_name, "priority": (fields.get("priority") or {}).get("name")},
        )

    if webhook_event == "jira:issue_updated":
        return normalise_event(
            source="jira", event_type="ticket_updated",
            title=f"{user} updated {key} ({status_name}): {summary}",
            actor=user, workspace_id=workspace_id, user_id=user_id,
            url=f"{base_url}/browse/{key}" if base_url else None,
            extra={"key": key, "status": status_name},
        )

    if webhook_event == "comment_created":
        comment = payload.get("comment", {})
        return normalise_event(
            source="jira", event_type="ticket_comment",
            title=f"{comment.get('author', {}).get('displayName', user)} commented on {key}",
            actor=comment.get("author", {}).get("displayName", user),
            workspace_id=workspace_id, user_id=user_id,
            url=f"{base_url}/browse/{key}" if base_url else None,
            extra={"key": key, "comment": comment.get("body")},
        )

    return None
