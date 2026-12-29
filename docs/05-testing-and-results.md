# 05 — Testing, Measurements & Results

## 1. Test Strategy
RoleLab uses layered automated verification:
1. **Unit Tests:** Metrics/FK heuristic, redaction regex/nested objects, Pydantic schema validation & strictness (`extra="forbid"`), `scrypt` hashing, JWT signing/tampering/expiry, `OpenAIProvider` HTTP error mapping.
2. **Guardrail & Fault-Injection Tests:** Step limit, per-call timeout, run deadline, exponential backoff retries, pre-call input & post-call output token budgets, empty/oversized output quarantine, isolation leak breach, malformed JSON handoff, post-mitigation banned-phrase re-validation.
3. **API & RBAC Integration Tests:** Full FastAPI contract via `httpx.AsyncClient` (`401` unauthenticated, `403` cross-role denial across all 4 roles × endpoints + run/trace/evidence ownership, `409` duplicates, `422` validation, `404` missing resources, Admin self-protection).
4. **Artifact & Secret-Hygiene Tests:** Validates all `traces/*.json` schema/JSON integrity and scans `backend/app/**/*.py` for hardcoded API keys, GitHub tokens, or signing secrets.
5. **Live Container E2E Tests:** Verified against the running PostgreSQL 16 + FastAPI + Nginx Compose stack on `http://localhost:5177`.

## 2. Test Suite Inventory (`backend/tests/`)
| Module | Focus |
|---|---|
| `conftest.py` | DB fixture (`TEST_DATABASE_URL` Postgres or in-memory SQLite `StaticPool`), seeded users/personas, `auth_headers`, `anon_client`, `client`, `StubProvider` |
| `test_api.py` | Health, persona CRUD + version bump, run/traces/evidence retrieval, 404/422, CORS |
| `test_assessment_requirements.py` | 1-to-1 checks for Tasks 1–5 + run deadline, pre-call budget, backoff, output validation, source secret scan |
| `test_auth_and_rbac.py` | `scrypt` hashing, token tamper/expiry, login, self-registration blocking `admin`, 4-role matrix, cross-role run denial, Admin user CRUD |
| `test_metrics.py` | Syllable counting, `<10` word handling, FK grade, jargon counts & word boundaries |
| `test_openai_provider.py` | Missing key guard, factory selection, response parsing, `429`/`5xx`/timeout/401/malformed JSON |
| `test_orchestrator_guardrails.py` | Step limit, budget exceeded, retry recovery/exhaustion, timeout, leak quarantine, bad JSON handoff, unmitigated failure, disabled persona skipping |
| `test_provider_and_seed.py` | Mock provider personas/scenarios, factory fallback, idempotent persona seeding |
| `test_redaction.py` | OpenAI key, Bearer token, quoted `api_key`, `SECRET-MARKER-*`, nested objects, `<4` char ignore rule |
| `test_rolelab.py` | Core end-to-end assessment regression suite (original test names preserved) |
| `test_schemas.py` | `PersonaCreate`/`PersonaUpdate`, request bounds, `HandoffPayload` validation |
| `test_traces_artifacts.py` | Real committed `traces/*.json` schema & redaction checks |

## 3. Verified Backend Test & Coverage Results
Commands executed from `backend/`:
```text
ruff check app alembic tests scripts  ->  All checks passed! (0 errors)
pytest -v --cov=app --cov-report=term-missing  ->  81 passed in 26.11s
Required test coverage of 85.0% reached. Total coverage: 94.88%
```

| Module | Stmts | Miss | Branch | BrPart | Cover |
|---|---:|---:|---:|---:|---:|
| `app/api/auth_routes.py` | 74 | 2 | 20 | 3 | 95% |
| `app/api/deps.py` | 32 | 9 | 10 | 2 | 69% |
| `app/api/routes.py` | 80 | 0 | 14 | 0 | **100%** |
| `app/config.py` | 21 | 0 | 0 | 0 | **100%** |
| `app/domain/metrics.py` | 38 | 0 | 16 | 0 | **100%** |
| `app/domain/schemas.py` | 132 | 2 | 6 | 2 | 97% |
| `app/main.py` | 8 | 0 | 0 | 0 | **100%** |
| `app/observability/redaction.py` | 20 | 0 | 14 | 0 | **100%** |
| `app/persistence/db.py` | 13 | 4 | 0 | 0 | 69% |
| `app/persistence/models.py` | 99 | 0 | 0 | 0 | **100%** |
| `app/persistence/seed.py` | 26 | 6 | 12 | 1 | 76% |
| `app/providers/base.py` | 10 | 0 | 0 | 0 | **100%** |
| `app/providers/factory.py` | 8 | 0 | 2 | 0 | **100%** |
| `app/providers/mock.py` | 31 | 0 | 16 | 0 | **100%** |
| `app/providers/openai_provider.py` | 33 | 1 | 8 | 1 | 95% |
| `app/security.py` | 75 | 6 | 10 | 2 | 91% |
| `app/services/orchestrator.py` | 219 | 8 | 28 | 2 | 96% |
| **TOTAL** | **919** | **38** | **156** | **13** | **94.88%** |

## 4. Measured Behaviour Delta Results (`scripts.run_tasks --task all`)
Input prompt: `"Explain how bounded retries protect an API workflow."` (`provider_mode=mock`, `model=rolelab-mock-v1`, `steps=3`, `tokens=322/2500`):

| Role | Words | FK Grade (heuristic) | Jargon Hits |
|---|---:|---:|---:|
| `auditor` | 47 | 13.68 | 9 |
| `planner` | 58 | 9.80 | 7 |
| `teacher` | 59 | 5.81 | 0 |

| Pairwise Comparison | Word Δ | Jargon Δ | FK Grade Δ |
|---|---:|---:|---:|
| `auditor_vs_planner` | `-11` | `+2` | `+3.88` |
| `auditor_vs_teacher` | `-12` | `+9` | `+7.87` |
| `planner_vs_teacher` | `-1` | `+7` | `+3.99` |

## 5. Task 3, 4 & 5 CLI Execution Summary
- **Task 3 (`isolation`):** `status=completed`, `isolation_verified=True`, `leaked_prompt=False`, `leaked_output=False`
- **Task 4 (`handoff`):** Valid run `status=completed` (`confidence=0.82`); invalid run `status=quarantined` (`VALIDATION_ERROR`)
- **Task 5 (`failure-log`):** `status=completed`, `failure_detected=True`, `triggered=['zero-risk', 'without exception']`, `followup_validation=mitigated_and_validated`

## 6. Generated & Redacted Trace Artifacts (`traces/`)
- `traces/sample_behavior_delta.json`
- `traces/sample_isolation.json`
- `traces/sample_handoff_and_failure.json`
- `traces/sample_failure_mitigation.json`

## 7. Frontend Build & Live Docker Compose E2E Results
- **Frontend Build:** `tsc -b && vite build` passed in `687 ms` (CSS `5.56 kB` gzip, JS `57.86 kB` gzip).
- **Docker Stack:** `rolelab_starter_repo-db-1`, `rolelab_starter_repo-api-1` (migrated to `0002_add_users_and_rbac`), and `rolelab_starter_repo-frontend-1` all report **Healthy**.
- **Live E2E Acceptance (`http://127.0.0.1:5177/api/v1` via Nginx proxy):**
  - `GET /health` → `200 {"status": "ok", "provider_mode": "mock"}`
  - Unauthenticated `GET /personas` → `401 Unauthorized`
  - `POST /auth/login` for `admin`, `teacher`, `auditor`, `planner` → `200` with exact `allowed_modules`
  - `teacher` calling `POST /runs/isolation` → `403 Forbidden`
  - `behavior-delta` traces → every `provider_call` has `validation_status == "valid"`
  - `isolation` → `isolation_verified == True`
  - `handoff?simulate_invalid=true` → `status == "quarantined"`
  - `failure-demo` (`apply_mitigation=true`) → `mitigation_verified == True`, `followup_validation == "mitigated_and_validated"`
- **Secret Hygiene Scan:** Zero hardcoded `sk-*` API keys, `ghp_*` tokens, or literal signing secrets in `backend/app/`, `frontend/src/`, or `traces/`. (Only the intentional synthetic `SECRET-MARKER-ALPHA-77` default test marker appears in the isolation schema/UI.)
