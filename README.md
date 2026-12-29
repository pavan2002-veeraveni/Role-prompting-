# RoleLab — Full-Stack Role Prompting Assessment (Topic 7)

RoleLab is a runnable, full-stack application implementing all five Topic 7 role-prompting tasks with explicit runtime guardrails, isolated agent sessions, schema-validated handoffs, live `OpenAIProvider` + deterministic mock modes, role-based access control (RBAC), structured redacted traces, Docker Compose packaging, and a GitHub Actions CI/CD pipeline.

> Full engineering documentation (planning, system design, codebase reference, implementation, execution, tests & results, and reflection) is available in [`docs/`](docs/README.md).

## Stack
- **Backend:** Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, `httpx`, `scrypt` + HMAC-SHA256 bearer auth
- **Database:** PostgreSQL 16 (via Docker Compose on host port `5433`, internal `db:5432`) or SQLite for quick local runs
- **Frontend:** React 18, TypeScript, Vite, handcrafted CSS design system, unprivileged Nginx reverse proxy
- **CI/CD:** Single end-to-end workflow in `.github/workflows/ci-cd.yml` (Ruff, Alembic migration cycle, PostgreSQL pytest + coverage gate, frontend build, Docker Compose E2E smoke tests, Trivy scan, GHCR publish)

## Quick Start (Docker Compose)
```bash
cp .env.example .env
docker compose up -d --build --wait
```
- **Frontend (Nginx + React):** `http://localhost:5177` (override via `FRONTEND_PORT`)
- **Backend API (direct):** `http://localhost:8007` (override via `API_PORT`)
- **Backend API (via Nginx proxy):** `http://localhost:5177/api/v1/health`
- **OpenAPI Docs:** `http://localhost:8007/docs`
- **PostgreSQL 16:** `localhost:5433` (override via `POSTGRES_PORT`)

### Provider Configuration (Environment Variables Only)
- Default: `LLM_PROVIDER=mock` (deterministic fixtures, zero API key required).
- Live OpenAI mode: set `LLM_PROVIDER=openai` and `OPENAI_API_KEY=<your-env-key>` (and optional `OPENAI_MODEL=gpt-4o-mini`).
- Auth signing key: set `AUTH_SECRET_KEY=<random-secret>` in production (ephemeral random secret generated if unset).

## Role-Based Login & Modules (RBAC)
Enforced on both the FastAPI server (`401`/`403`) and the React UI:

| Role | Demo Account | Unlocked Modules |
|---|---|---|
| `admin` | `admin` / `Admin@12345` | Personas (CRUD + toggle), Behavior Delta, Session Isolation, Structured Handoff, Failure Demo, Traces, **Users & Roles** |
| `teacher` | `teacher` / `Teacher@12345` | Personas (read-only), Behavior Delta, Traces |
| `auditor` | `auditor` / `Auditor@12345` | Personas (read-only), Session Isolation, Failure Demo, Traces |
| `planner` | `planner` / `Planner@12345` | Personas (read-only), Behavior Delta, Structured Handoff, Traces |

## Single-Command Assessment Task Runners
Run from `backend/`:
```bash
python -m scripts.run_tasks --task persona-registry   # Task 1
python -m scripts.run_tasks --task behavior-delta     # Task 2
python -m scripts.run_tasks --task isolation          # Task 3
python -m scripts.run_tasks --task handoff            # Task 4
python -m scripts.run_tasks --task failure-log        # Task 5
python -m scripts.run_tasks --task all --write-traces # All tasks + export traces/
```

### Measured Behaviour Delta Output (`--task behavior-delta`, mock mode)
| Role | Word Count | Flesch-Kincaid Grade (heuristic) | Jargon Count |
|---|---:|---:|---:|
| `auditor` | 47 | 13.68 | 9 |
| `planner` | 58 | 9.80 | 7 |
| `teacher` | 59 | 5.81 | 0 |

Pairwise deltas:
- `auditor_vs_planner`: words `-11`, jargon `+2`, FK grade `+3.88`
- `auditor_vs_teacher`: words `-12`, jargon `+9`, FK grade `+7.87`
- `planner_vs_teacher`: words `-1`, jargon `+7`, FK grade `+3.99`

## Runtime Guardrails
| Control | Implementation | Evidence |
|---|---|---|
| Step limit | `MAX_STEPS_PER_RUN` cap | `limit_reached` / `STEP_LIMIT` trace (`"Step limit reached."`) |
| Timeout | Per-call `asyncio.wait_for` (`PER_CALL_TIMEOUT_SECONDS`) | `provider_retry` / `TimeoutError` with `timeout_seconds` |
| Run deadline | `RUN_DEADLINE_SECONDS` monotonic check | `deadline_exceeded` / `RUN_DEADLINE` trace |
| Retry | Exponential backoff capped at `MAX_RETRIES` | `provider_retry` with `backoff_seconds` progression |
| Token budget | Pre-call input estimate + post-call check | `budget_exceeded` / `BUDGET_EXCEEDED` trace |
| Validation | Non-empty/max-length output, `HandoffPayload` (`extra="forbid"`), banned-phrase re-validation on mitigated outputs | `output_quarantined`, `handoff_quarantined`, `mitigation_failed` |
| Secret hygiene | Keys env-only; regex + explicit secret redaction in traces; ephemeral fallback `AUTH_SECRET_KEY` | `test_guardrail_no_hardcoded_secrets_in_app_source` |

## Automated Tests & Evidence
```bash
cd backend
python -m pip install -r requirements.txt
ruff check app alembic tests scripts
pytest -v --cov=app --cov-report=term-missing
```
Latest verified run:
```text
All checks passed! (ruff)
83 passed in 25.15s
Required test coverage of 85.0% reached. Total coverage: 94.88%
```

## Sample Traces (Real Generated & Redacted)
Committed in `traces/`:
- `traces/sample_behavior_delta.json`
- `traces/sample_isolation.json`
- `traces/sample_handoff_and_failure.json`
- `traces/sample_failure_mitigation.json`
- `traces/sample_guardrails_evidence.json`

## Secret Hygiene Verification
Checked with `test_guardrail_no_hardcoded_secrets_in_app_source` and `test_committed_trace_artifacts_are_valid_and_redacted` — zero API keys, bearer tokens, or literal signing secrets exist in `backend/app/`, `frontend/src/`, or `traces/`.

## Documentation
Full planning, architecture diagrams, implementation details, execution guide, testing/measurement results, and submission checklist live in [`docs/`](docs/README.md).

## Reflection (~300 words)
Building RoleLab highlights that role prompting is an engineering systems problem rather than a copywriting exercise. A persona only becomes reliable when its objective, tone, and hard constraints are stored as versioned, structured data and injected consistently into the system prompt instead of ad-hoc prompt strings. Measuring behavior deltas across the same input—using word count, a documented Flesch-Kincaid Grade Level estimate, and a versioned jargon list—makes persona shifts observable (for example, `auditor` at grade 13.68 with 9 jargon hits versus `teacher` at grade 5.81 with 0 jargon hits) while acknowledging that readability metrics are heuristics rather than quality scores.

Two runtime boundaries matter most in multi-agent workflows: isolation and handoff validation. Keeping each agent's message array local to a single session ID ensures that sensitive markers or assumptions introduced in Agent A never leak into Agent B, while automated redaction guarantees secret markers never persist in trace summaries. Likewise, requiring a researcher to emit a typed, schema-validated `HandoffPayload` (with `extra="forbid"`) before a reviewer executes prevents malformed or injected fields from corrupting downstream reasoning; invalid payloads are quarantined instead of silently passed along.

Finally, deterministic mock fixtures paired with a real environment-configured `OpenAIProvider` make it possible to reproduce persona-induced accuracy failures on demand—such as an overly terse auditor prompt collapsing an unverified check into a zero-risk conclusion—and prove that an uncertainty checklist plus post-mitigation re-validation catches regressions even if a follow-up response still emits unqualified claims. Enforcing step limits, per-call timeouts, run deadlines, exponential-backoff retries, pre/post-call token budgets, RBAC authentication, and secret hygiene ensures the system fails loudly and safely rather than silently degrading.
