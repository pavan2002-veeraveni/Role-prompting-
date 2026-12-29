# 01 — Planning & Requirements

## 1. Objective
Build and validate **RoleLab**, a full-stack AI engineering workbench implementing **Topic 7 — Create and Validate Role Prompting** with production-grade guardrails, real multi-provider support (deterministic `mock` + live `openai`), role-based access control (RBAC), containerization, automated CI/CD, and verifiable test evidence.

## 2. Functional Requirements

### Core Assessment Tasks
| Task | Marks | Requirement | Acceptance Criteria |
|---|---:|---|---|
| Task 1 — Persona Registry | 15 | Define 3 roles (`teacher`, `auditor`, `planner`) with objective, tone, and hard constraints in config/DB | Versioned CRUD API, idempotent seeding, system prompt includes `hard_constraints`, CLI runnable, success & failure tests |
| Task 2 — Behaviour Delta | 20 | Quantify differences (reading level, jargon, length) across roles on one task | Same prompt across enabled personas, FK grade estimate, jargon v1.0 hits, pairwise deltas, CLI table, tests |
| Task 3 — Role Isolation | 20 | Two agents in one process must not leak each other's history | Separate message arrays/session IDs, secret marker injected into Agent A only, leakage check on Agent B prompt & output, trace redaction |
| Task 4 — Role Handoff | 25 | Pass a task from `researcher` to `reviewer` via a structured handoff object | Typed `HandoffPayload` v1.0 (`extra="forbid"`), reviewer receives validated object only, invalid payloads quarantined |
| Task 5 — Failure Log | 20 | Demonstrate one persona-induced accuracy failure and mitigation | Reproduces terse-auditor `"zero-risk"` claim, applies uncertainty checklist, **re-validates** mitigated output |

### Additional Platform Requirements
- **RBAC Login System:** Authenticated workspace with 4 roles (`admin`, `teacher`, `auditor`, `planner`) restricting both UI modules and FastAPI endpoints (`401`/`403`).
- **Docker Packaging:** Multi-stage, non-root containers for PostgreSQL 16, FastAPI API, and Nginx-served React frontend.
- **CI/CD Pipeline:** Single end-to-end GitHub Actions workflow covering lint, migrations, PostgreSQL tests + coverage gate, frontend build, Docker Compose E2E smoke tests, Trivy scan, and GHCR publish.
- **Professional UI:** Clean, responsive, easy-to-understand interface replacing raw JSON dumps with structured visual panels and collapsible raw JSON drawers.

## 3. Non-Functional Requirements & Guardrails
| Category | Requirement | Implementation Target |
|---|---|---|
| Step Limit | Cap loop iterations/API hops | `MAX_STEPS_PER_RUN=10` |
| Timeout | Prevent hanging provider calls | `PER_CALL_TIMEOUT_SECONDS=5.0` |
| Run Deadline | Cap total workflow wall time | `RUN_DEADLINE_SECONDS=30.0` |
| Retry | Exponential backoff on transient errors | `MAX_RETRIES=2` (capped backoff) |
| Token Budget | Refuse requests exceeding budget | Pre-call input estimate + post-call usage check |
| Validation | Never return unvalidated model output | Non-empty / `MAX_OUTPUT_CHARS`, Pydantic `HandoffPayload`, banned-phrase re-validation |
| Secret Hygiene | No keys/tokens in source or traces | Env-only `OPENAI_API_KEY`, ephemeral fallback `AUTH_SECRET_KEY`, regex/explicit redaction |
| Code Quality | Automated lint, type-check, coverage | Ruff 0 errors, strict `tsc -b`, pytest coverage `>= 85%` |

## 4. Assumptions & Limitations
- Default `LLM_PROVIDER=mock` provides **deterministic reproducibility** for testing and CI without external API keys; mock outputs do **not** prove live LLM accuracy.
- Live OpenAI mode activates automatically when `LLM_PROVIDER=openai` and `OPENAI_API_KEY` is provided in the environment.
- Flesch-Kincaid Grade Level is computed via a transparent syllable heuristic for texts `>= 10` words (`None` for shorter texts) and is documented as a heuristic rather than a quality score.
- Optional Stretch Task (wiring into Topic 1's agent loop) is out of scope because the Topic 1 codebase is not present in this repository.

## 5. Risks & Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| Hardcoded secrets committed to repo | Security failure / lost marks | Env-only keys, ephemeral random `AUTH_SECRET_KEY` fallback, automated source & trace scan test |
| Host port collisions on developer machines | Docker startup failure | Configurable `POSTGRES_PORT`/`API_PORT`/`FRONTEND_PORT` defaults (`5433`/`8007`/`5177`) |
| Unverified mitigation claiming success | False positive on Task 5 | Re-runs `BANNED_UNQUALIFIED_PHRASES` check on mitigated output (`mitigation_failed` if violated) |
| Role privilege escalation via self-signup | RBAC bypass | `RegisterRequest.role` strictly allows `teacher \| auditor \| planner` (never `admin`) |
| Malformed/injected handoff payload | Downstream prompt corruption | `HandoffPayload` uses `ConfigDict(extra="forbid")` and quarantines failures before reviewer runs |
