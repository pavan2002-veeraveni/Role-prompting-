# 03 — Codebase Structure & Reference

## 1. Repository Layout
```text
RoleLab_Starter_Repo/
├── .github/workflows/
│   └── ci-cd.yml                      # Single end-to-end CI/CD pipeline
├── .dockerignore                      # Root Docker ignore rules
├── .env.example                       # Environment template (no real secrets)
├── docker-compose.yml                 # Hardened db + api + frontend stack
├── README.md                          # Quickstart, commands, evidence, reflection
├── docs/                              # Full engineering & assessment docs
├── traces/                            # Real generated & redacted JSON traces
│   ├── sample_behavior_delta.json
│   ├── sample_isolation.json
│   ├── sample_handoff_and_failure.json
│   └── sample_failure_mitigation.json
├── backend/
│   ├── Dockerfile                     # Multi-stage (base/builder/test/runtime)
│   ├── entrypoint.sh                  # Alembic migrate -> seed -> exec uvicorn
│   ├── alembic.ini                    # Alembic config (prepend_sys_path & logger qualnames)
│   ├── pyproject.toml                 # pytest, pytest-asyncio, coverage (85%), Ruff
│   ├── requirements.txt               # Exact pinned Python dependencies
│   ├── alembic/
│   │   ├── env.py                     # Reads DATABASE_URL from app.config.settings
│   │   └── versions/
│   │       ├── 0001_initial_schema.py # Core 6 tables
│   │       └── 0002_add_users_and_rbac.py # users table + run provenance columns
│   ├── scripts/
│   │   └── run_tasks.py               # Single-command CLI for Tasks 1-5 & trace export
│   ├── app/
│   │   ├── config.py                  # Pydantic Settings (env-only keys, ephemeral secret fallback)
│   │   ├── main.py                    # FastAPI app, CORS, router mounting
│   │   ├── security.py                # scrypt hashing, HMAC tokens, RBAC policy maps
│   │   ├── api/
│   │   │   ├── deps.py                # get_current_user, require_permission, require_roles
│   │   │   ├── auth_routes.py         # /auth/* and Admin /users/* routes
│   │   │   └── routes.py              # /health, /personas, /runs/*, traces & evidence
│   │   ├── domain/
│   │   │   ├── metrics.py             # Syllable counter, FK grade estimate, jargon v1.0
│   │   │   └── schemas.py             # All Pydantic v2 request/response/handoff schemas
│   │   ├── observability/
│   │   │   └── redaction.py           # Regex + extra_secrets redaction for traces
│   │   ├── persistence/
│   │   │   ├── db.py                  # Engine, SessionLocal, Base, get_db
│   │   │   ├── models.py              # SQLAlchemy 2.0 ORM models
│   │   │   └── seed.py                # Idempotent default personas & demo RBAC users
│   │   ├── providers/
│   │   │   ├── base.py                # ModelProvider protocol, ProviderResult, TransientProviderError
│   │   │   ├── mock.py                # DeterministicMockProvider
│   │   │   ├── openai_provider.py     # Real httpx OpenAI Chat Completions adapter
│   │   │   └── factory.py             # Selects openai or mock from env config
│   │   └── services/
│   │       └── orchestrator.py        # BoundedRunner & all guardrails/workflows
│   └── tests/
│       ├── conftest.py                # SQLite/PostgreSQL fixtures, auth_headers, StubProvider
│       ├── test_api.py                # REST contract, CRUD, 404/422, CORS
│       ├── test_assessment_requirements.py # 1-to-1 Task 1-5 & guardrail tests
│       ├── test_auth_and_rbac.py      # Auth, tokens, RBAC matrix, cross-role isolation
│       ├── test_metrics.py            # Readability & jargon unit tests
│       ├── test_openai_provider.py    # Live adapter contract & error mapping tests
│       ├── test_orchestrator_guardrails.py # Guardrails, retries, timeouts, quarantines
│       ├── test_provider_and_seed.py  # Mock provider scenarios & idempotent seeding
│       ├── test_redaction.py          # Secret redaction unit tests
│       ├── test_rolelab.py            # Original 8 assessment integration tests
│       ├── test_schemas.py            # Pydantic validation boundary tests
│       └── test_traces_artifacts.py   # Validates traces/*.json schema & secret hygiene
└── frontend/
    ├── Dockerfile                     # Multi-stage (deps/dev/builder/runtime)
    ├── nginx.conf                     # Unprivileged Nginx, gzip, headers, /api proxy
    ├── index.html                     # Google Fonts (Inter + JetBrains Mono)
    ├── package.json                   # React 18 + TypeScript + Vite 6
    ├── tsconfig.json                  # Strict TS isolated with types: ["vite/client"]
    ├── vite.config.ts                 # Vite configuration
    └── src/
        ├── main.tsx                   # Entry point importing styles.css
        ├── vite-env.d.ts              # Vite client env types
        ├── types.ts                   # Shared TypeScript interfaces
        ├── styles.css                 # Handcrafted CSS design system
        ├── App.tsx                    # Role-aware workbench shell & 6 workflow views
        └── components/
            ├── AuthScreen.tsx         # Role-based Sign In / Create Account & quick-fill demo
            └── UsersModule.tsx        # Admin-only user creation & role/status management
```

## 2. API Endpoint Reference
| Method | Endpoint | Auth / Permission | Purpose |
|---|---|---|---|
| `GET` | `/api/v1/health` | Public | Liveness & active `provider_mode` |
| `POST` | `/api/v1/auth/login` | Public | Username or email + password → bearer token + `allowed_modules` |
| `POST` | `/api/v1/auth/register` | Public | Self-signup (`teacher`/`auditor`/`planner` only) |
| `GET` | `/api/v1/auth/me` | Authenticated | Current user profile & permissions |
| `POST` | `/api/v1/auth/logout` | Authenticated | Stateless logout acknowledgment |
| `GET` | `/api/v1/users` | `users:manage` (`admin`) | List all accounts (no `password_hash`) |
| `POST` | `/api/v1/users` | `users:manage` (`admin`) | Create account with any role |
| `PATCH` | `/api/v1/users/{id}` | `users:manage` (`admin`) | Update role/status/name/password (self-protected) |
| `GET` | `/api/v1/personas` | `personas:read` | List registered personas ordered by `key` |
| `POST` | `/api/v1/personas` | `personas:write` (`admin`) | Create persona (`409` on duplicate key) |
| `PATCH` | `/api/v1/personas/{id}` | `personas:write` (`admin`) | Partial update + increments `version` |
| `POST` | `/api/v1/runs/behavior-delta` | `runs:behavior_delta` | Compare all enabled personas on one prompt |
| `POST` | `/api/v1/runs/isolation` | `runs:isolation` | Verify secret marker isolation between Agent A & B |
| `POST` | `/api/v1/runs/handoff` | `runs:handoff` | Researcher → Reviewer schema v1.0 handoff (`?simulate_invalid=true`) |
| `POST` | `/api/v1/runs/failure-demo` | `runs:failure_demo` | Reproduce zero-risk claim failure & optional mitigation |
| `GET` | `/api/v1/runs/{run_id}` | Authenticated + task perm | Fetch persisted run |
| `GET` | `/api/v1/runs/{run_id}/traces` | `traces:read` + task perm | Fetch ordered redacted trace events |
| `GET` | `/api/v1/runs/{run_id}/evidence` | `traces:read` + task perm | Fetch evidence envelope with mock-mode caveat |

## 3. Environment Variables Reference
| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./rolelab.db` | SQLAlchemy DB URL (PostgreSQL in Docker/CI) |
| `LLM_PROVIDER` | `mock` | `mock` (deterministic) or `openai` (live API) |
| `OPENAI_API_KEY` | `""` | Env-only OpenAI key (never hardcoded) |
| `OPENAI_MODEL` | `gpt-4o-mini` | Model used by `OpenAIProvider` |
| `MAX_STEPS_PER_RUN` | `10` | Hard cap on provider hops/attempts |
| `PER_CALL_TIMEOUT_SECONDS` | `5.0` | Timeout per model call |
| `RUN_DEADLINE_SECONDS` | `30.0` | Total wall-clock deadline per run |
| `MAX_RETRIES` | `2` | Max retry count on transient/timeout errors |
| `MAX_INPUT_CHARS` | `4000` | Prompt character cap |
| `MAX_TOKEN_BUDGET` | `2500` | Default per-run token budget |
| `MAX_OUTPUT_CHARS` | `8000` | Output length cap in validator |
| `AUTH_SECRET_KEY` | ephemeral random | HMAC signing key (set explicitly in production) |
| `AUTH_TOKEN_TTL_MINUTES` | `480` | Bearer token lifetime |
| `SEED_DEMO_USERS` | `true` | Toggle seeded demo RBAC accounts |
| `POSTGRES_PORT` | `5433` | Host port mapped to container `5432` |
| `API_PORT` | `8007` | Host port mapped to container `8000` |
| `FRONTEND_PORT` | `5177` | Host port mapped to container `8080` |
| `VITE_API_BASE_URL` | `/api/v1` (Docker) | Frontend API base URL |
