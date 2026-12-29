# 05 — Execution Guide

## 1. Run Full Stack with Docker Compose (Recommended)
```powershell
Copy-Item .env.example .env
docker compose up -d --build --wait
```
Open in your browser:
- **Frontend UI:** `http://localhost:5177`
- **API Health (proxied):** `http://localhost:5177/api/v1/health`
- **API Health (direct):** `http://localhost:8007/api/v1/health`
- **OpenAPI Swagger Docs:** `http://localhost:8007/docs`
- **PostgreSQL 16:** `localhost:5433` (user/pass/db: `rolelab`/`rolelab`/`rolelab`)

To override host ports (e.g., on a clean machine):
```powershell
$env:POSTGRES_PORT="5432"; $env:API_PORT="8000"; $env:FRONTEND_PORT="5173"
docker compose up -d --build --wait
```

To inspect logs or tear down:
```powershell
docker compose ps
docker compose logs -f api
docker compose down -v
```

## 2. Run Locally Without Docker
### Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m app.persistence.seed
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Frontend
```powershell
cd frontend
npm install
npm run dev
```

## 3. Run Assessment Tasks via Single-Command CLI
From `backend/`:
```powershell
python -m scripts.run_tasks --task persona-registry
python -m scripts.run_tasks --task behavior-delta
python -m scripts.run_tasks --task isolation
python -m scripts.run_tasks --task handoff
python -m scripts.run_tasks --task failure-log
python -m scripts.run_tasks --task all --write-traces
```

To run against the live OpenAI API (optional; key in env only):
```powershell
$env:LLM_PROVIDER="openai"
$env:OPENAI_API_KEY="your-key-here"
$env:OPENAI_MODEL="gpt-4o-mini"
python -m scripts.run_tasks --task behavior-delta
```

## 4. Authenticated API Quick Test
```powershell
# Login as Admin
$login = Invoke-RestMethod -Method Post -Uri "http://localhost:8007/api/v1/auth/login" `
  -ContentType "application/json" `
  -Body '{"username":"admin","password":"Admin@12345"}'
$headers = @{ Authorization = "Bearer $($login.access_token)" }

# List personas
Invoke-RestMethod -Uri "http://localhost:8007/api/v1/personas" -Headers $headers

# Run Behavior Delta
Invoke-RestMethod -Method Post -Uri "http://localhost:8007/api/v1/runs/behavior-delta" `
  -Headers $headers -ContentType "application/json" `
  -Body '{"input_text":"Explain how bounded retries protect an API workflow.","token_budget":2500}'
```

## 5. Run Tests & Linting
```powershell
cd backend
ruff check app alembic tests scripts
pytest -v --cov=app --cov-report=term-missing
```

## 6. Build Frontend Production Bundle
```powershell
cd frontend
npm run build
```

## 7. Demo Login Credentials (Mock / Assessment Mode)
- **Admin:** `admin` / `Admin@12345`
- **Teacher:** `teacher` / `Teacher@12345`
- **Auditor:** `auditor` / `Auditor@12345`
- **Planner:** `planner` / `Planner@12345`

*(For production, set a persistent random `AUTH_SECRET_KEY` and set `SEED_DEMO_USERS=false`.)*
