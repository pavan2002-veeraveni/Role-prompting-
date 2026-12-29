# 06 — Tests, Measurements & Verification Results

## 1. Automated Backend Test Summary
Command:
```text
pytest -v --cov=app --cov-report=term-missing
```
Result:
- **83 passed, 0 failed** in `25.15s` (Python 3.13.15, pytest 9.2.0)
- **Total branch + line coverage: `94.88%`** (CI gate: `85.0%`)
- **Ruff lint (`ruff check app alembic tests scripts`): `All checks passed!`**

### Coverage Breakdown by Module
| Module | Statements | Branches | Coverage |
|---|---:|---:|---:|
| `app/api/routes.py` | 80 | 14 | **100%** |
| `app/api/auth_routes.py` | 74 | 20 | **95%** |
| `app/api/deps.py` | 32 | 10 | **69%** |
| `app/config.py` | 21 | 0 | **100%** |
| `app/domain/metrics.py` | 38 | 16 | **100%** |
| `app/domain/schemas.py` | 132 | 6 | **97%** |
| `app/main.py` | 8 | 0 | **100%** |
| `app/observability/redaction.py` | 20 | 14 | **100%** |
| `app/persistence/db.py` | 13 | 0 | **69%** |
| `app/persistence/models.py` | 99 | 0 | **100%** |
| `app/persistence/seed.py` | 26 | 12 | **76%** |
| `app/providers/base.py` | 10 | 0 | **100%** |
| `app/providers/factory.py` | 8 | 2 | **100%** |
| `app/providers/mock.py` | 31 | 16 | **100%** |
| `app/providers/openai_provider.py` | 33 | 8 | **95%** |
| `app/security.py` | 75 | 10 | **91%** |
| `app/services/orchestrator.py` | 219 | 28 | **96%** |
| **TOTAL** | **919** | **156** | **94.88%** |

## 2. Test Inventory by File
| Test File | Focus |
|---|---|
| `tests/test_assessment_requirements.py` | 1-to-1 Task 1–5 checks (system prompt constraints, blank update rejection, delta validation, `extra="forbid"`, `mitigation_failed` quarantine) + run deadline, pre-call budget refusal, exponential backoff log, empty/oversized output quarantine, hardcoded secret scan |
| `tests/test_auth_and_rbac.py` | `scrypt` hashing, token tamper/expiry, idempotent user seeding, `401` unauth checks, login by username/email, self-signup blocking `admin`, full 4×8 role→endpoint matrix, cross-role run/trace/evidence isolation, Admin user CRUD + self-disable/self-demote guard |
| `tests/test_openai_provider.py` | Missing API key guard, factory selection, completion parsing, HTTP `429`/`500`/`502`/`503`/`504` transient mapping, `ReadTimeout` mapping, HTTP `401` non-retryable error, malformed response handling |
| `tests/test_orchestrator_guardrails.py` | Step limit, token budget exceeded, transient retry recovery & exhaustion, timeout retries, isolation leak quarantine & trace redaction, malformed JSON handoff quarantine, unmitigated failure quarantine, disabled persona exclusion & pairwise deltas |
| `tests/test_api.py` | Health, persona CRUD + version increment + 409/404, run/trace/evidence retrieval, missing run 404/empty traces, 422 input validation, CORS |
| `tests/test_redaction.py` | OpenAI-style key, Bearer token, quoted `api_key`/`api-key`, `SECRET-MARKER-*`, `extra_secrets` length guard, nested `redact_obj` |
| `tests/test_metrics.py` | Syllable counting edge cases, `< 10` word FK handling, jargon counting & word boundaries |
| `tests/test_schemas.py` | `PersonaCreate`/`PersonaUpdate`, task/isolation/failure request bounds, `HandoffPayload` validation |
| `tests/test_provider_and_seed.py` | Mock provider personas/scenarios, factory fallback, idempotent persona seeding |
| `tests/test_traces_artifacts.py` | Validates all `traces/*.json` artifacts for required keys and zero unredacted secrets |
| `tests/test_rolelab.py` | Original 8 end-to-end assessment tests (preserved and upgraded to RBAC fixtures) |

## 3. CLI Runner Verification & Measured Behaviour Delta
Command: `python -m scripts.run_tasks --task all --write-traces` (mock mode, `rolelab-mock-v1`)

| Role | Words | Flesch-Kincaid Grade (heuristic) | Jargon Hits | Tokens | Latency (ms) | Est. Cost (USD) |
|---|---:|---:|---:|---:|---:|---:|
| `auditor` | 47 | 13.68 | 9 | 92 | 0.08 | 0.000055 |
| `planner` | 58 | 9.80 | 7 | 114 | 0.06 | 0.000068 |
| `teacher` | 59 | 5.81 | 0 | 116 | 0.04 | 0.000070 |

Pairwise deltas:
- `auditor_vs_planner`: `word_count_delta = -11`, `jargon_count_delta = +2`, `reading_level_delta = +3.88`
- `auditor_vs_teacher`: `word_count_delta = -12`, `jargon_count_delta = +9`, `reading_level_delta = +7.87`
- `planner_vs_teacher`: `word_count_delta = -1`, `jargon_count_delta = +7`, `reading_level_delta = +3.99`

Task results:
- **Task 1:** 3 personas seeded (`auditor`, `planner`, `teacher`, v1, enabled, 3 hard constraints each).
- **Task 2:** `completed`, `steps=3`, `tokens=322/2500`, saved `traces/sample_behavior_delta.json`.
- **Task 3:** `completed`, `isolation_verified=True`, `leaked_prompt=False`, `leaked_output=False`, saved `traces/sample_isolation.json`.
- **Task 4:** valid run `completed` (`confidence=0.82`); invalid run `quarantined` (`VALIDATION_ERROR`), saved `traces/sample_handoff_and_failure.json`.
- **Task 5:** `completed`, `failure_detected=True`, `followup_validation=mitigated_and_validated`, triggered `['zero-risk', 'without exception']`, saved `traces/sample_failure_mitigation.json`.
- **Guardrails Suite:** step limit, timeout, retry backoff, pre-call token budget refusal, and empty-output quarantine all executed and saved `traces/sample_guardrails_evidence.json`.

## 4. Frontend Build Verification
Command: `npm --prefix frontend run build` (`tsc -b && vite build`)
- **Result:** Passed with 0 TypeScript errors in `1.05s` (Docker) / `687ms` (local)
- `dist/index.html`: `0.75 kB` (`0.43 kB` gzip)
- `dist/assets/index-*.css`: `27.34 kB` (`5.56 kB` gzip)
- `dist/assets/index-*.js`: `190.12 kB` (`57.85 kB` gzip)

## 5. Live Docker Compose E2E QA Results
- Containers healthy: `rolelab_starter_repo-db-1`, `rolelab_starter_repo-api-1`, `rolelab_starter_repo-frontend-1`.
- Database migrations applied cleanly through `0002_add_users_and_rbac`.
- Verified live via Nginx proxy (`http://127.0.0.1:5177/api/v1`):
  - `GET /health` → `200 {"status": "ok", "provider_mode": "mock"}`
  - Unauthenticated `GET /personas` → `401 Unauthorized`
  - All 4 demo logins (`admin`, `teacher`, `auditor`, `planner`) → `200` with exact `allowed_modules`
  - `teacher` calling `POST /runs/isolation` → `403 Forbidden`
  - `auditor` calling `POST /runs/handoff` → `403 Forbidden`
  - `planner` calling `GET /users` → `403 Forbidden`
  - `admin` `POST /runs/behavior-delta` → `200 completed`, all trace events `validation_status == "valid"`
  - `admin` `POST /runs/isolation` → `200`, `isolation_verified == True`
  - `admin` `POST /runs/handoff?simulate_invalid=true` → `200`, `status == "quarantined"`
  - `admin` `POST /runs/failure-demo` → `200`, `mitigation_verified == True`

## 6. Secret Hygiene Audit
- Automated regex scan across `backend/app/**/*.py`, `frontend/src/**/*.tsx`, and `traces/*.json` confirmed **zero** OpenAI keys (`sk-*`), GitHub tokens (`ghp_*`), or hardcoded signing secrets.
- Only the intentional synthetic test marker default `SECRET-MARKER-ALPHA-77` exists in the isolation request schema and UI input field.
