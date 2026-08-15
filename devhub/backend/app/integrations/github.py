"""GitHub webhook payload verification + normalisation into DevHub events."""
import hashlib
import hmac

from app.core.config import get_settings
from app.core.event_bus import normalise_event

settings = get_settings()


# def verify_signature(payload_body: bytes, signature_header: str | None) -> bool:
#     if not settings.GITHUB_WEBHOOK_SECRET:
#         return True  # allow during local dev if no secret configured
#     if not signature_header:
#         return False
#     expected = "sha256=" + hmac.new(
#         settings.GITHUB_WEBHOOK_SECRET.encode(), payload_body, hashlib.sha256
#     ).hexdigest()
#     return hmac.compare_digest(expected, signature_header)
def verify_signature(payload_body: bytes, signature_header: str | None) -> bool:
    if not settings.GITHUB_WEBHOOK_SECRET:
        return True

    if not signature_header:
        return False

    expected = "sha256=" + hmac.new(
        settings.GITHUB_WEBHOOK_SECRET.encode(),
        payload_body,
        hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(expected, signature_header)
# def verify_signature(payload_body: bytes, signature_header: str | None) -> bool:
#     print("=" * 60)
#     print("Configured Secret:", repr(settings.GITHUB_WEBHOOK_SECRET))
#     print("Received Signature:", signature_header)

#     if not settings.GITHUB_WEBHOOK_SECRET:
#         print("No webhook secret configured")
#         return True

#     expected = "sha256=" + hmac.new(
#         settings.GITHUB_WEBHOOK_SECRET.encode("utf-8"),
#         payload_body,
#         hashlib.sha256,
#     ).hexdigest()

#     print("Expected Signature:", expected)

#     match = hmac.compare_digest(expected, signature_header or "")
#     print("Match:", match)
#     print("=" * 60)

#     return match
def normalise_github_event(event_name: str, payload: dict, workspace_id: str, user_id: str | None = None) -> dict | None:
    repo = payload.get("repository", {}).get("full_name", "unknown/repo")

    if event_name == "push":
        pusher = payload.get("pusher", {}).get("name", "someone")
        commits = payload.get("commits", [])
        commit_msg = commits[-1]["message"] if commits else "(no commits)"
        return normalise_event(
            source="github",
            event_type="push",
            title=f"{pusher} pushed {len(commits)} commit(s) to {repo}: {commit_msg}",
            actor=pusher,
            workspace_id=workspace_id, user_id=user_id,
            url=payload.get("compare"),
            extra={"repo": repo, "ref": payload.get("ref"), "commits": [c.get("message") for c in commits]},
        )

    if event_name == "pull_request":
        action = payload.get("action")
        pr = payload.get("pull_request", {})
        return normalise_event(
            source="github",
            event_type=f"pr_{action}",
            title=f"{pr.get('user', {}).get('login')} {action} PR #{pr.get('number')}: {pr.get('title')}",
            actor=pr.get("user", {}).get("login", "someone"),
            workspace_id=workspace_id, user_id=user_id,
            url=pr.get("html_url"),
            extra={"repo": repo, "number": pr.get("number"), "state": pr.get("state")},
        )

    if event_name == "issues":
        action = payload.get("action")
        issue = payload.get("issue", {})
        return normalise_event(
            source="github",
            event_type=f"issue_{action}",
            title=f"{issue.get('user', {}).get('login')} {action} issue #{issue.get('number')}: {issue.get('title')}",
            actor=issue.get("user", {}).get("login", "someone"),
            workspace_id=workspace_id, user_id=user_id,
            url=issue.get("html_url"),
            extra={"repo": repo, "number": issue.get("number")},
        )

    if event_name == "pull_request_review":
        review = payload.get("review", {})
        pr = payload.get("pull_request", {})
        return normalise_event(
            source="github",
            event_type="pr_review",
            title=f"{review.get('user', {}).get('login')} reviewed PR #{pr.get('number')} ({review.get('state')})",
            actor=review.get("user", {}).get("login", "someone"),
            workspace_id=workspace_id, user_id=user_id,
            url=review.get("html_url"),
            extra={"repo": repo, "state": review.get("state")},
        )

    return None
