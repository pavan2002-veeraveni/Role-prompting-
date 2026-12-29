# 07 — Submission Checklist, Challenges & Reflection

## 1. Submission Checklist
- [x] Single project folder containing backend, frontend, migrations, scripts, tests, Docker, CI/CD, and docs.
- [x] Exact pinned dependencies (`backend/requirements.txt`, `frontend/package.json` + `package-lock.json`).
- [x] `traces/` folder with **4 real generated, redacted JSON traces** (exceeds minimum of 3).
- [x] `backend/tests/` folder with **81 passing tests** and **94.88% coverage**, summarized in `README.md` and `docs/06_tests_and_results.md`.
- [x] `README.md` with setup commands, single-command runner for every task, measurements, guardrails, and ~300-word reflection.
- [x] Zero API keys, tokens, or personal data anywhere in source or traces.
- [x] Production multi-stage Dockerfiles + hardened `docker-compose.yml` running healthy live.
- [x] Single end-to-end GitHub Actions CI/CD workflow (`.github/workflows/ci-cd.yml`).
- [x] Role-based login & dynamic module enforcement (`admin`, `teacher`, `auditor`, `planner`).
- [ ] **External manual step:** Record Loom/YouTube demo video showcasing execution, RBAC login, and test outputs.
- [ ] **External manual step:** Push project folder to a public GitHub repository.

## 2. Challenges Encountered & Fixes Applied
1. **Starter repo syntax error (`backend/app/observability/redaction.py`):** Line 7 had unescaped double quotes inside a double-quoted raw regex string, preventing module import. Fixed with triple-single-quoted raw string syntax.
2. **Alembic startup failures inside Docker:**
   - `/opt/venv/bin/alembic` couldn't import `app` → added `PYTHONPATH="/app"` in Dockerfile, `python -m alembic` in `entrypoint.sh`, and `prepend_sys_path = .` in `alembic.ini`.
   - `KeyError: 'qualname'` in Python `logging.config.fileConfig` → added missing `qualname = sqlalchemy.engine` and `qualname = alembic` in `alembic.ini`.
3. **Host port collisions (`5432`, `8000`, `5173`):** Existing local Docker stacks occupied those ports. Updated RoleLab defaults to `5433`, `8007`, and `5177` (overridable via env vars) without disturbing other containers.
4. **TypeScript parent-directory `@types` leak:** `tsc -b` resolved stray types from `C:\Users\chinn\node_modules`. Isolated with `"types": ["vite/client"]` in `frontend/tsconfig.json`.
5. **Stubbed OpenAI adapter & missing prompt constraints:** Implemented real async `OpenAIProvider` (`httpx`), injected `hard_constraints` into persona system prompts, enforced `RUN_DEADLINE_SECONDS`, added pre-call input budget refusal, enforced `extra="forbid"` on `HandoffPayload`, and added post-mitigation banned-phrase re-validation.
6. **Hardcoded dev signing secret:** Replaced literal default `AUTH_SECRET_KEY` with ephemeral `secrets.token_urlsafe(32)` fallback when unset.

## 3. Known Limitations & Future Improvements
- **Mock vs Live Accuracy:** Default `mock` mode validates system mechanics deterministically and does **not** prove real LLM output accuracy. Run with `LLM_PROVIDER=openai` and a valid `OPENAI_API_KEY` for live-model evaluations.
- **Readability Heuristic:** Flesch-Kincaid Grade Level is a surface heuristic rather than a semantic quality score.
- **Token Estimation:** Pre-call estimation uses a `chars // 4` heuristic; switching to model-specific tokenization (`tiktoken`) would improve budget precision for live models.
- **Stateless Token Revocation:** Access tokens are HMAC-signed and stateless; adding a Redis-backed revocation list would allow immediate server-side invalidation on logout or role change.
- **Stretch Task:** Integrating RoleLab's persona runner into a separate Topic 1 agent loop was out of scope because Topic 1 code is not part of this repository.

## 4. Reflection (~300 words)
Building RoleLab highlights that role prompting is an engineering systems problem rather than a copywriting exercise. A persona only becomes reliable when its objective, tone, and hard constraints are stored as versioned, structured data and injected consistently into the system prompt instead of ad-hoc prompt strings. Measuring behavior deltas across the same input—using word count, a documented Flesch-Kincaid Grade Level estimate, and a versioned jargon list—makes persona shifts observable (for example, `auditor` at grade 13.68 with 9 jargon hits versus `teacher` at grade 5.81 with 0 jargon hits) while acknowledging that readability metrics are heuristics rather than quality scores.

Two runtime boundaries matter most in multi-agent workflows: isolation and handoff validation. Keeping each agent's message array local to a single session ID ensures that sensitive markers or assumptions introduced in Agent A never leak into Agent B, while automated redaction guarantees secret markers never persist in trace summaries. Likewise, requiring a researcher to emit a typed, schema-validated `HandoffPayload` (with `extra="forbid"`) before a reviewer executes prevents malformed or injected fields from corrupting downstream reasoning; invalid payloads are quarantined instead of silently passed along.

Finally, deterministic mock fixtures paired with a real environment-configured `OpenAIProvider` make it possible to reproduce persona-induced accuracy failures on demand—such as an overly terse auditor prompt collapsing an unverified check into a zero-risk conclusion—and prove that an uncertainty checklist plus post-mitigation re-validation catches regressions even if a follow-up response still emits unqualified claims. Enforcing step limits, per-call timeouts, run deadlines, exponential-backoff retries, pre/post-call token budgets, RBAC authentication, and secret hygiene ensures the system fails loudly and safely rather than silently degrading.
