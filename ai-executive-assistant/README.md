# AI Executive Assistant

AI-powered executive assistant with Gmail, Calendar, Contacts, email prioritization, meeting scheduling, and WhatsApp alerts.

---

## Prerequisites

- **Python 3.11+**
- **Node.js 18+**
- **Google Cloud OAuth credentials** (required for login)
- **Gemini API key** (required for AI features)
- Optional: Docker (Postgres, Redis, Celery), Twilio (WhatsApp)

---

## First-time setup

```bash
cd ai-executive-assistant
make setup
```

Edit `.env` in this folder (copy from `.env.example` if needed):

| Variable | Required | Purpose |
|----------|----------|---------|
| `GOOGLE_CLIENT_ID` | Yes | Google OAuth login |
| `GOOGLE_CLIENT_SECRET` | Yes | Google OAuth login |
| `GOOGLE_REDIRECT_URI` | Yes | `http://localhost:8000/api/auth/google/callback` |
| `FRONTEND_URL` | Yes | Match Vite port, e.g. `http://localhost:5173` |
| `JWT_SECRET_KEY` | Yes | Any long random string |
| `SECRET_KEY` | Yes | Any long random string |
| `GEMINI_API_KEY` | Yes (for AI) | Email summarization & agents |
| Twilio vars | Optional | WhatsApp notifications |

**Google Cloud Console:**
1. Create OAuth 2.0 Web client
2. Redirect URI: `http://localhost:8000/api/auth/google/callback`
3. Enable: Gmail, Calendar, People, Drive APIs
4. Add your email as a test user (if app is in Testing mode)

---

## How to run (local development)

You need **two terminals**. Always run `make` from **`ai-executive-assistant/`** (project root), not from `backend/`.

### Terminal 1 — Backend API

```bash
cd ai-executive-assistant
make dev-backend
```

- API: http://localhost:8000
- Docs: http://localhost:8000/api/docs
- Health: http://localhost:8000/api/health

> If you are inside `backend/`, you can also run `make dev-backend` (delegates to parent).

### Terminal 2 — Frontend UI

```bash
cd ai-executive-assistant
make dev-frontend
```

- App: http://localhost:5173 (or 5174 if 5173 is busy)
- If port differs, update `FRONTEND_URL` in `.env` and restart backend

### Login flow

1. Open http://localhost:5173/login
2. Click **Continue with Google**
3. After consent, you are redirected to the dashboard

---

## Full stack with Docker (optional)

For background email polling, Redis caching, and Celery workers:

```bash
cd ai-executive-assistant
make docker-up
```

This starts Postgres, Redis, ChromaDB, backend, Celery, and frontend.

---

## Common errors

| Problem | Solution |
|---------|----------|
| `No rule to make target 'dev-backend'` | Run `make` from `ai-executive-assistant/`, not `backend/` |
| Cannot reach backend on login | Start `make dev-backend` first |
| OAuth callback 400 | Close old callback tabs; login again from `/login` |
| Empty inbox after sync | Click sync in Inbox; ensure `GEMINI_API_KEY` is set |
| APIs return 401 | Log out and log in again |

---

## Project structure

```
ai-executive-assistant/
├── .env                 # Config (backend loads from here)
├── Makefile             # Run all commands from here
├── backend/             # FastAPI + AI agents
├── frontend/            # React dashboard
└── docker-compose.yml   # Full stack
```

---

## Useful commands

```bash
make dev-backend      # Start API server
make dev-frontend     # Start React dev server
make docker-up        # Start all Docker services
make docker-down      # Stop Docker services
make install-backend  # Reinstall Python deps
make install-frontend # Reinstall npm deps
make test             # Run backend tests (after pip install -r requirements.txt)
```
