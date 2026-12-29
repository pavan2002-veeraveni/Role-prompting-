# 04 — Execution & Operations Guide

## 1. Prerequisites
- **Docker Desktop** (recommended for full-stack PostgreSQL + API + Nginx)
- **Python 3.11+** (for local CLI tasks and pytest)
- **Node.js 20+** (for local frontend dev/build)

## 2. Environment Variables (`.env.example`)
| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://rolelab:rolelab@db:5432/rolelab` | DB URL (or `sqlite:///./rolelab.db`) |
| `LLM_PROVIDER` | `mock` | `mock` (deterministic) or `openai` (live API) |
| `OPENAI_API_KEY` | `""` | Env-only OpenAI key (required only when `LLM_PROVIDER=openai`) |
| `OPENAI_MODEL` | `gpt-4o-mini` | Model used by `OpenAIProvider` |
| `MAX_STEPS_PER_RUN` | `10` | Hard cap on step iterations per run |
| `PER_CALL_TIMEOUT_SECONDS` | `5.0` | Timeout per provider request |
| `RUN_DEADLINE_SECONDS` | `30.0` | Total wall-clock deadline per run |
| `MAX_RETRIES` | `2` | Max retry attempts on transient errors |
| `MAX_INPUT_CHARS` | `4000` | Max input prompt length |
| `MAX_TOKEN_BUDGET` | `2500` | Default per-run token budget |
| `AUTH_SECRET_KEY` | *(ephemeral random if unset)* | Persistent HMAC signing key for production |
| `AUTH_TOKEN_TTL_MINUTES` | `480` | Bearer token expiration window |
| `SEED_DEMO_USERS` | `true` | Seed 4 demo RBAC logins on startup (`false` in prod) |
| `POSTGRES_PORT` / `API_PORT` / `FRONTEND_PORT` | `5433` / `8007` / `5177` | Host port overrides for Docker Compose |

## 3. Running with Docker Compose (Recommended)
```bash
cp .env.example .env
docker compose up -d --build --wait
```
Verify running services:
- **Frontend UI:** `http://localhost:5177`
- **API via Nginx proxy:** `http://localhost:5177/api/v1/health`
- **API direct:** `http://localhost:8007/api/v1/health`
- **OpenAPI Docs:** `http://localhost:8007/docs`
- **PostgreSQL 16:** `localhost:5433`

Stop and remove containers (keeping DB volume):
```bash
docker compose down
```
Stop and wipe DB volume completely:
```bash
docker compose down -v
```

### Demo RBAC Credentials
| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `Admin@12345` |
| Teacher | `teacher` | `Teacher@12345` |
| Auditor | `auditor` | `Auditor@12345` |
| Planner | `planner` | `Planner@12345` |

## 4. Running Locally Without Docker
**Backend:**
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m app.persistence.seed
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
**Frontend:**
```bash
cd frontend
npm install
npm run dev
```

## 5. Single-Command Assessment Task Runners
From `backend/`:
```bash
python -m scripts.run_tasks --task persona-registry    # Task 1
python -m scripts.run_tasks --task behavior-delta      # Task 2
python -m scripts.run_tasks --task isolation           # Task 3
python -m scripts.run_tasks --task handoff             # Task 4
python -m scripts.run_tasks --task failure-log         # Task 5
python -m scripts.run_tasks --task all --write-traces  # All tasks + regenerate traces/*.json
```

## 6. Switching to Live OpenAI Mode
Set environment variables (never commit keys to source):
```bash
export LLM_PROVIDER=openai
export OPENAI_API_KEY="your-key-from-env"
export OPENAI_MODEL=gpt-4o-mini
python -m scripts.run_tasks --task all
```

## 7. Troubleshooting
- **Port already allocated:** Override via `POSTGRES_PORT=5440 API_PORT=8010 FRONTEND_PORT=5180 docker compose up -d --build`.
- **Stale UI in browser:** Hard refresh with `Ctrl+Shift+R`.
- **Re-check container logs:** `docker compose logs -f api` or `docker compose logs -f frontend`.
- **Reset local SQLite DB:** Delete `backend/rolelab.db` and re-run `python -m app.persistence.seed`.
