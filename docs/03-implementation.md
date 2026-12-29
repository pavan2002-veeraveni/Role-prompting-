# 03 — Implementation Details

## 1. Repository Structure
```text
RoleLab_Starter_Repo/
├── .github/workflows/ci-cd.yml      # Single end-to-end CI/CD pipeline
├── docker-compose.yml               # Hardened Postgres 16 + API + Nginx stack
├── .env.example                     # Environment variable template (no real secrets)
├── backend/
│   ├── Dockerfile                   # Multi-stage: base -> builder -> test -> runtime (non-root)
│   ├── entrypoint.sh                # Runs Alembic upgrade head + idempotent seed + exec uvicorn
│   ├── alembic.ini                  # Migration config (prepend_sys_path + logger qualnames)
│   ├── alembic/versions/
│   │   ├── 0001_initial_schema.py   # personas, runs, agent_sessions, handoffs, failure_records, trace_events
│   │   └── 0002_add_users_and_rbac.py # users table + runs.created_by_* provenance columns
│   ├── pyproject.toml               # pytest, pytest-asyncio, coverage gate (85%), Ruff config
│   ├── requirements.txt             # Exact pinned runtime & test dependencies
│   ├── scripts/run_tasks.py         # Single-command CLI runner for Tasks 1-5 + trace export
│   ├── app/
│   │   ├── config.py                # Pydantic Settings (env-only keys, ephemeral secret fallback)
│   │   ├── security.py              # scrypt hashing, HMAC-SHA256 tokens, RBAC policy map
│   │   ├── main.py                  # FastAPI app, CORS, auth_router + router registration
│   │   ├── api/
│   │   │   ├── deps.py              # Bearer extraction, get_current_user, require_permission
│   │   │   ├── auth_routes.py       # /auth/* and Admin-only /users endpoints
│   │   │   └── routes.py            # /health, /personas, /runs/* with RBAC + run provenance
│   │   ├── domain/
│   │   │   ├── metrics.py           # Syllable counter, FK grade heuristic, jargon v1.0 matcher
│   │   │   └── schemas.py           # Pydantic v2 DTOs (HandoffPayload extra="forbid")
│   │   ├── observability/
│   │   │   └── redaction.py         # Regex + explicit secret redaction for strings/objects
│   │   ├── persistence/
│   │   │   ├── db.py                # SQLAlchemy 2.0 engine & session generator
│   │   │   ├── models.py            # ORM models (7 tables)
│   │   │   └── seed.py              # Idempotent seeding for 3 personas + 4 RBAC demo users
│   │   ├── providers/
│   │   │   ├── base.py              # ModelProvider protocol, ProviderResult, TransientProviderError
│   │   │   ├── mock.py              # DeterministicMockProvider for all roles & scenarios
│   │   │   ├── openai_provider.py   # Live OpenAI Chat Completions adapter (httpx)
│   │   │   └── factory.py           # Selects OpenAIProvider or DeterministicMockProvider
│   │   └── services/
│   │       └── orchestrator.py      # BoundedRunner (7 guardrails + all task workflows)
│   └── tests/                       # 10 modules, 81 automated tests (94.88% coverage)
├── frontend/
│   ├── Dockerfile                   # Multi-stage: deps -> dev -> builder -> runtime (nginx-unprivileged)
│   ├── nginx.conf                   # Security headers, gzip, /healthz, /api/ reverse proxy
│   ├── tsconfig.json                # Strict TS with isolated types: ["vite/client"]
│   └── src/
│       ├── types.ts                 # Shared TypeScript interfaces
│       ├── styles.css               # Custom CSS design system & responsive layouts
│       ├── App.tsx                  # Authenticated dynamic-module workspace
│       └── components/
│           ├── AuthScreen.tsx       # Split-panel Sign In / Sign Up + 1-click demo logins
│           └── UsersModule.tsx      # Admin-only Users & Roles management module
├── traces/                          # 4 real generated, redacted JSON traces
└── docs/                            # Complete project & assessment documentation
```

## 2. Key Engineering Decisions
1. **Stdlib Crypto (`scrypt` + HMAC-SHA256):** Zero fragile C-extension wheels (`bcrypt`/`passlib`) across Python 3.11/3.13, memory-hard hashing with per-user random salt, constant-time signature and hash comparison.
2. **Real Live Provider + Deterministic Mock Default:** `OpenAIProvider` uses already-pinned `httpx` to call OpenAI Chat Completions directly when `LLM_PROVIDER=openai` and `OPENAI_API_KEY` are set, while `mock` keeps tests and CI deterministic with zero API cost.
3. **Hard Constraints in System Prompt:** `build_persona_system_prompt()` explicitly serializes `objective`, `tone`, and all `hard_constraints` into the system message.
4. **Strict Post-Generation Validation:** Every call validates non-empty text and `max_output_chars`; `HandoffPayload` forbids unknown extra keys (`extra="forbid"`); `run_failure_demo` re-validates the mitigated response against `BANNED_UNQUALIFIED_PHRASES`.
5. **Unprivileged Container Hardening:** Backend runs as UID `10001` (`appuser`), frontend runs as `nginx` (`nginxinc/nginx-unprivileged:1.27-alpine` on port `8080`), Compose enforces `no-new-privileges:true`, healthchecks on all services, and `condition: service_healthy` startup ordering.
6. **Single-Origin Nginx Reverse Proxy:** Frontend builds with `VITE_API_BASE_URL=/api/v1` and proxies `/api/` to `http://api:8000` using a variable-based `proxy_pass` and Docker DNS resolver (`127.0.0.11`) so Nginx boots reliably even if DNS resolves lazily.

## 3. GitHub Actions CI/CD Pipeline (`.github/workflows/ci-cd.yml`)
1. **`backend-quality`** (PostgreSQL 16 service container): syntax check, Ruff lint, trace JSON & secret hygiene validation, Alembic `upgrade head → downgrade base → upgrade head`, double idempotent seed verification, pytest with `--cov-fail-under=85`, coverage artifact upload.
2. **`frontend-quality`**: Node 20 install (`npm ci` / `npm install`), `tsc --noEmit`, `vite build`, artifact upload.
3. **`docker-build-and-smoke`**: runs backend `--target test` image, boots `docker compose up -d --build --wait`, executes live RBAC + workflow + Nginx proxy smoke checks (`401`/`403`/`200`), dumps logs on failure, tears down always, scans both `runtime` images with Trivy (`CRITICAL,HIGH`, `ignore-unfixed: true`).
4. **`publish`** (`main` & `v*` tags): pushes versioned `api` and `frontend` images to GHCR with Buildx cache, `provenance: true`, and `sbom: true`.
5. **`deploy-production`**: triggers authenticated `DEPLOY_WEBHOOK_URL` rollout when configured in the `production` environment.

## 4. Defects Caught & Fixed During Engineering Review
| Defect | Root Cause | Resolution |
|---|---|---|
| `SyntaxError` in `backend/app/observability/redaction.py:7` | Unescaped `"` inside double-quoted raw regex string | Switched regex literal to triple-single-quoted raw string |
| `tsc -b` error (`TS6053`) in frontend | Missing `vite/client` types and parent directory `@types` leak | Added `vite-env.d.ts` and `"types": ["vite/client"]` in `tsconfig.json` |
| Docker DB bind conflict on port `5432` | Existing local stack occupied `5432`, `8000`, `5173` | Changed Compose defaults to `5433`, `8007`, `5177` (env-overridable) |
| `ModuleNotFoundError: No module named 'app'` in API container | Console script `alembic` sets `sys.path[0]` to `/opt/venv/bin` | Added `PYTHONPATH="/app"`, `python -m alembic`, and `prepend_sys_path = .` |
| `KeyError: 'qualname'` in Alembic startup | Missing `qualname` under `[logger_sqlalchemy]` & `[logger_alembic]` | Added both `qualname` entries in `backend/alembic.ini` |
| Hardcoded `AUTH_SECRET_KEY` literal in `config.py` | Static dev default in source | Replaced with ephemeral `secrets.token_urlsafe(32)` fallback |
| `OpenAIProvider` stubbed in `factory.py` | Always returned mock even with key | Implemented real `httpx`-based `OpenAIProvider` |
| Unvalidated `mitigated_output` & missing `hard_constraints` in system prompt | Logic gaps in `orchestrator.py` | Added `build_persona_system_prompt()` and post-mitigation phrase re-validation |
| Unused `RUN_DEADLINE_SECONDS` & missing pre-call budget check | Partial guardrail enforcement | Enforced both inside `BoundedRunner._call_with_guards()` |
