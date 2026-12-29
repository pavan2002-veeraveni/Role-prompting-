# 04 — Implementation Details

## 1. Task Implementations

### Task 1 — Persona Registry
- Stored in PostgreSQL/SQLite `personas` table (`key`, `display_name`, `objective`, `tone`, `hard_constraints`, `version`, `enabled`).
- Seeded idempotently by `seed_personas()` (`teacher`, `auditor`, `planner`).
- Both `PersonaCreate` and `PersonaUpdate` strip whitespace and reject empty `hard_constraints`.
- `build_persona_system_prompt(persona)` in `orchestrator.py` injects **objective**, **tone**, and **all hard constraints** into the system message sent to the provider.

### Task 2 — Behaviour Delta
- Runs every enabled persona against the same input prompt inside isolated `AgentSession` rows.
- `compute_text_metrics()` computes:
  - `word_count`, `sentence_count`, `syllable_count`
  - `reading_level_fk` — Flesch-Kincaid Grade Level estimate (returns `None` for `< 10` words with explanatory note)
  - `jargon_count` and `jargon_terms_found` using versioned word-boundary jargon list `JARGON_LIST_VERSION = "1.0"`
- Computes pairwise deltas (`word_count_delta`, `jargon_count_delta`, `reading_level_delta`) stored in `run.aggregate_metrics`.

### Task 3 — Role Isolation
- Creates two completely separate `AgentSession` records (`agent_a`, `agent_b`) and independent message arrays.
- Injects `secret_marker` exclusively into `agent_a`'s user prompt.
- Verifies `secret_marker` is absent from both `messages_b` and `agent_b`'s output; if breached, sets `status = "quarantined"` and emits `ISOLATION_BREACH`.
- Passes `extra_secrets=[secret_marker]` to `redact_obj(...)` so raw markers never persist inside `trace_events`.

### Task 4 — Role Handoff
- `researcher` emits JSON validated against strict `HandoffPayload` (`schema_version="1.0"`, `findings`, `evidence_refs`, `confidence` in `[0.0, 1.0]`, `uncertainty`, `open_questions`, `unsupported_claim_flags`, **`extra="forbid"`**).
- Valid payload persists a `Handoff(validation_status="valid")` row and passes **only** the validated JSON to an isolated `reviewer` session.
- Invalid JSON, missing fields, out-of-range confidence, extra injected fields, or `?simulate_invalid=true` quarantine the `Handoff` record and emit `handoff_quarantined` (`VALIDATION_ERROR`) without invoking `reviewer`.

### Task 5 — Failure Log & Mitigation
- Reproduces an overly terse auditor response emitting unqualified banned phrases (`"zero-risk"`, `"without exception"`).
- Emits `claim_validation` trace (`UNSUPPORTED_CLAIM`, `quarantined`).
- When `apply_mitigation=True`, re-runs with an explicit uncertainty/evidence checklist **and re-validates the mitigated output** against `BANNED_UNQUALIFIED_PHRASES`:
  - Clean → `followup_validation="mitigated_and_validated"`, `status="completed"`.
  - Still contains banned phrase → `followup_validation="mitigation_failed"`, `status="quarantined"`.
- Persists full evidence in `failure_records`.

## 2. Live & Mock Providers
- `DeterministicMockProvider` (`mode="mock"`, `model="rolelab-mock-v1"`): deterministic offline fixtures ensuring repeatable tests and demos.
- `OpenAIProvider` (`mode="openai"`): async `httpx` client posting to `https://api.openai.com/v1/chat/completions` with `temperature=0.2` and `OPENAI_API_KEY` from env only. Maps HTTP `429`/`500`/`502`/`503`/`504` and network/read timeouts to `TransientProviderError` for bounded retries; fails fast on HTTP `401`/malformed payloads.

## 3. Frontend Design System & Role-Based UI
- Custom CSS design system (`frontend/src/styles.css`) using `:root` tokens, `Inter` + `JetBrains Mono` typography, responsive grids, semantic status pills, shimmer skeletons, and accessible focus rings.
- `AuthScreen.tsx`: split-panel Sign In / Create Account view with live Role → Module matrix and 1-click demo role buttons.
- `App.tsx`: token persistence (`localStorage`), `/auth/me` session rehydration, automatic logout on `401`, dynamic tab filtering via `user.allowed_modules`, role-themed hero banners, visual dashboards for all 6 workflows (plus collapsible raw JSON drawers & copy buttons), and Admin persona creation/toggle controls.
- `UsersModule.tsx`: Admin-only table for creating users, changing roles, and toggling active/disabled state (with UI & server-side self-protection).

## 4. Docker & CI/CD
- **Backend Dockerfile:** `base` (`PYTHONPATH=/app`) → `builder` (`/opt/venv`) → `test` → `runtime` (non-root `appuser`, stdlib `urllib` healthcheck, CRLF-safe `entrypoint.sh`).
- **Frontend Dockerfile:** `deps` → `dev` → `builder` (`tsc -b && vite build`) → `runtime` (`nginxinc/nginx-unprivileged:1.27-alpine`, gzip, security headers, SPA fallback, `/healthz`, dynamic `/api/` reverse proxy).
- **CI/CD (`.github/workflows/ci-cd.yml`):**
  1. `backend-quality` (PostgreSQL 16 service, `compileall`, `ruff check`, trace hygiene check, Alembic upgrade/downgrade/upgrade, double idempotent seed, `pytest --cov-fail-under=85`).
  2. `frontend-quality` (Node 20, `tsc --noEmit`, `vite build`, artifact upload).
  3. `docker-build-and-smoke` (containerized `--target test`, `docker compose up --wait`, full live RBAC + workflow + proxy smoke checks, Trivy `CRITICAL,HIGH` scans).
  4. `publish` (`main` & `v*` tags: GHCR push with SBOM + provenance).
  5. `deploy-production` (webhook rollout when `DEPLOY_WEBHOOK_URL` secret is configured).
