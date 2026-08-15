"""
DevHub backend entrypoint.

Run locally with:
    uvicorn app.main:app --reload --port 8000
"""

from urllib.parse import urlsplit

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import ensure_indexes

from app.auth.oauth import router as oauth_router
from app.routers.auth import router as auth_router
from app.routers.dev_auth import router as dev_auth_router
from app.routers.integrations import router as integrations_router
from app.routers.webhooks import router as webhooks_router
from app.routers.events import router as events_router
from app.routers.chat import router as chat_router
from app.routers import github
from app.routers import slack
from app.routers import jira, jira_auth
from app.routers import confluence

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await ensure_indexes()
    yield


app = FastAPI(
    title="DevHub API",
    description="Unified GitHub + Slack + Jira workspace with AI Assistant",
    version="1.0.0",
    lifespan=lifespan,
)

def _origin_only(url: str) -> str:
    """Origins never include a path -- if FRONTEND_URL has one
    (e.g. http://localhost:5500/frontend), strip it so the CORS
    comparison against the browser's Origin header actually matches."""
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        _origin_only(settings.FRONTEND_URL),
        "http://localhost:5500",
        "http://127.0.0.1:5500",
    ],
    # Local static-file servers (VS Code Live Server, `python -m http.server`,
    # etc.) don't always land on port 5500 -- fall back to allowing any
    # localhost/127.0.0.1 port during development.
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1):\d+$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Authentication
app.include_router(auth_router)
app.include_router(dev_auth_router)

# OAuth
app.include_router(oauth_router)

# Core APIs
app.include_router(integrations_router)
app.include_router(webhooks_router)
app.include_router(events_router)
app.include_router(chat_router)

# Integrations
app.include_router(github.router)
app.include_router(slack.router)
app.include_router(jira.router)
app.include_router(jira_auth.router)
app.include_router(confluence.router)


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "service": "devhub-api"
    }