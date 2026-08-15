# DevHub — Unified GitHub · Slack · Jira · Confluence Workspace

DevHub connects GitHub, Slack, Jira and Confluence into one OAuth-authenticated
workspace with a live, unified activity feed and a built-in AI assistant that
can answer cross-tool questions like "who pushed code today" or "what tickets
are still open."

## Stack

| Layer       | Choice                                                            |
|-------------|--------------------------------------------------------------------|
| Frontend    | Plain HTML / CSS / JS (no build step)                              |
| Backend     | FastAPI (Python, async)                                            |
| Database    | MongoDB (Motor async driver) — works with local Mongo or Atlas/Supabase-style hosted Mongo |
| Real-time   | In-process asyncio pub/sub + WebSocket (replaces Kafka — see below) |
| AI          | Anthropic Claude, via tool-use over the unified events collection  |
| Auth        | OAuth2 against GitHub, Slack, and Atlassian (Jira + Confluence)    |

### Why no Kafka

A message broker like Kafka earns its keep when you have many independent
consumer services scaling separately. DevHub's job is simpler: normalise
webhook payloads and fan them out to connected browser clients. An in-process
`asyncio` pub/sub (`backend/app/core/event_bus.py`) does that with zero extra
infrastructure. If you later split the webhook ingestion and the dashboard
into separate services, swap `EventBus` for `redis.asyncio`'s pub/sub — the
publish/subscribe method calls are deliberately written to make that an easy
swap, not a rewrite.

## How "update in one reflects in others" works

Every tool's webhook payload (GitHub push, Slack message, Jira ticket,
Confluence page) is converted into one common shape:

```json
{
  "source": "github",
  "event_type": "push",
  "title": "...",
  "actor": "...",
  "url": "...",
  "created_at": "..."
}
```

That normalised event is (1) saved to MongoDB and (2) broadcast over
WebSocket to every connected dashboard. The AI assistant queries the exact
same collection, so a question like "what did the team ship today" pulls
GitHub, Jira, Slack and Confluence activity together in one answer — there's
only ever one source of truth.

## Project layout

```
devhub/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app + router wiring
│   │   ├── core/                # config, mongo, event bus, JWT sessions
│   │   ├── auth/oauth.py        # GitHub / Slack / Atlassian OAuth2 flows
│   │   ├── integrations/        # per-tool webhook signature + normalisation
│   │   ├── routers/             # webhooks, events, integrations, chat, dev-login
│   │   └── ai/chatbot.py        # Claude tool-use assistant
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .env.example
├── frontend/
│   ├── login.html               # connect-your-tools screen
│   ├── index.html               # dashboard (timeline + chat dock)
│   ├── auth-success.html        # OAuth redirect landing page
│   ├── css/                     # tokens.css, login.css, dashboard.css
│   └── js/                      # config.js, api.js, login.js, dashboard.js, chat.js
└── docker-compose.yml
```

## Running it locally

### 1. Backend

```bash
cd backend
cp .env.example .env        # fill in OAuth app credentials + ANTHROPIC_API_KEY
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

You need a local or hosted MongoDB instance — set `MONGO_URI` in `.env`
accordingly (a free MongoDB Atlas cluster works fine).

### 2. Frontend

The frontend has no build step. Serve the `frontend/` folder with any static
server, e.g.:

```bash
cd frontend
python -m http.server 5500
```

Then open `http://localhost:5500/login.html`.

### 3. Try it without real OAuth apps first

Click **"Use a demo account instead"** on the login screen. This calls
`/api/dev/login` and `/api/dev/seed-demo-events` so you can see the live
timeline, stat cards and AI assistant working against sample cross-tool data
before you wire up real GitHub/Slack/Atlassian OAuth apps.

### 4. Connecting real tools

* **GitHub** — create an OAuth app at github.com/settings/developers, set the
  callback URL to `http://localhost:8000/api/auth/github/callback`, and also
  add a repo webhook pointing at `http://localhost:8000/api/webhooks/github`
  (content type `application/json`, secret matching `GITHUB_WEBHOOK_SECRET`).
* **Slack** — create an app at api.slack.com/apps, enable Event Subscriptions
  pointed at `http://localhost:8000/api/webhooks/slack`, and set OAuth
  redirect to `http://localhost:8000/api/auth/slack/callback`.
* **Jira / Confluence** — create an OAuth 2.0 (3LO) app at
  developer.atlassian.com/console/myapps, redirect URI
  `http://localhost:8000/api/auth/atlassian/callback`; add webhooks from each
  product's admin settings pointing at `/api/webhooks/jira` and
  `/api/webhooks/confluence` respectively.

For local webhook testing, tunnel your backend with a tool like `ngrok` and
use the public URL in place of `localhost:8000`.

### 5. Docker (backend + Mongo only)

```bash
docker compose up --build
```

Then serve `frontend/` separately as in step 2.

## AI assistant

The assistant (`backend/app/ai/chatbot.py`) is given a single read-only tool,
`search_events`, scoped to the unified MongoDB `events` collection. Claude
decides when to call it (with source/time/text filters) to answer questions
like "who pushed code", "what's open in Jira", or "summarise Slack activity
today" — grounded in real data instead of guessing.

## Security notes for production use

* OAuth tokens are stored server-side only; the browser only ever holds a
  short-lived DevHub session JWT.
* Set a strong, random `APP_SECRET_KEY` and rotate it if ever exposed.
* The `/api/dev/*` routes are for local development only — remove or gate
  them behind an environment flag before deploying publicly.
* Webhook signature verification is implemented for GitHub and Slack; keep
  `GITHUB_WEBHOOK_SECRET` / `SLACK_SIGNING_SECRET` set in production.
