# 01 — Planning & Requirements

## 1. Purpose
RoleLab implements **Topic 7 — Create and Validate Role Prompting** as a runnable, production-style full-stack application. Every persona, isolation boundary, schema-gated handoff, failure mitigation, guardrail, RBAC role, and test is executable and backed by persisted trace evidence.

## 2. Assessment Rubric Mapping (100 Marks)
| Criterion | Marks | How RoleLab Satisfies It |
|---|---:|---|
| Working code | 25 | End-to-end Docker Compose stack (`db`, `api`, `frontend`), local FastAPI/Vite dev, and single-command CLI runner (`python -m scripts.run_tasks`) |
| Correctness of core technique | 20 | Versioned persona registry with `hard_constraints` injected into system prompts, real `OpenAIProvider` (`httpx`), deterministic mock mode, true session isolation, strict `HandoffPayload` (`extra="forbid"`), and post-mitigation re-validation |
| Testing & evidence | 15 | 81 passing pytest tests (94.88% coverage), 4 real redacted JSON traces in `traces/`, live Docker E2E checks, and Ruff lint clean |
| Robustness | 15 | Step limit, per-call timeout, run deadline, exponential-backoff retries, pre/post-call token budgets, output validation, RBAC (`401`/`403`), and graceful quarantines |
| Measurement | 10 | Word count, Flesch-Kincaid Grade Level estimate, jargon count (versioned list v1.0), pairwise deltas, latency (`duration_ms`), and token estimates |
| Traceability | 10 | Persisted `trace_events` table with correlation IDs, step numbers, session IDs, validation status, error categories, and secret redaction |
| Code quality | 5 | Clean layered architecture, Pydantic v2 typing, Ruff linting, non-root Docker images, and zero hardcoded API keys or signing secrets |

## 3. Core Tasks & Deliverables
| Task | Marks | Objective | Entry Point |
|---|---:|---|---|
| Task 1 — Persona Registry | 15 | Define 3 roles (`teacher`, `auditor`, `planner`) with objective, tone, and hard constraints | `GET/POST/PATCH /api/v1/personas`, `--task persona-registry` |
| Task 2 — Behaviour Delta | 20 | Quantify reading level, jargon, and length shifts across roles on one prompt | `POST /api/v1/runs/behavior-delta`, `--task behavior-delta` |
| Task 3 — Role Isolation | 20 | Prove two agents in one process never leak session history or secret markers | `POST /api/v1/runs/isolation`, `--task isolation` |
| Task 4 — Role Handoff | 25 | Validate structured Researcher → Reviewer handoff object; quarantine malformed payloads | `POST /api/v1/runs/handoff`, `--task handoff` |
| Task 5 — Failure Log | 20 | Reproduce persona-induced accuracy failure and verify mitigation | `POST /api/v1/runs/failure-demo`, `--task failure-log` |

## 4. Incremental Delivery Plan
```mermaid
flowchart LR
    P1["Phase 1: Core Fixes & Config"] --> P2["Phase 2: Docker & Compose"]
    P2 --> P3["Phase 3: CI/CD Pipeline"]
    P3 --> P4["Phase 4: Frontend UI & CSS"]
    P4 --> P5["Phase 5: RBAC Auth & Modules"]
    P5 --> P6["Phase 6: QA Audit, OpenAI Provider & Traces"]
    P6 --> P7["Phase 7: Documentation & Submission"]
```

## 5. Key Engineering Decisions
- **Dual Provider Modes:** `LLM_PROVIDER=mock` (default) guarantees deterministic offline reproducibility and CI stability; `LLM_PROVIDER=openai` activates the real `OpenAIProvider` using `OPENAI_API_KEY` from environment variables only.
- **Database Portability:** PostgreSQL 16 in Docker Compose and CI (with Alembic migrations `0001` → `0002`); SQLite supported for zero-dependency local dev and unit tests.
- **Zero-Bloat RBAC Security:** Python stdlib `scrypt` salted password hashing and HMAC-SHA256 signed bearer tokens (`exp`, `sub`, `role`, `typ`) avoid fragile C-extension wheel failures across Python 3.11/3.13.
- **Fail-Safe Guardrails:** Every provider call is wrapped in `BoundedRunner._call_with_guards` enforcing deadline, input budget, step limit, timeout, exponential backoff retries, output budget, and content validation.
- **Host Port Isolation:** Default Compose host ports (`5433`, `8007`, `5177`) avoid collisions with local PostgreSQL or other running projects while keeping internal container networking standard (`db:5432`, `api:8000`, `frontend:8080`).

## 6. Risk Register & Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| Persona bleed between agents | Sensitive context leaking into downstream responses | Separate `AgentSession` rows and isolated message arrays per agent; automated leak detection and trace redaction |
| Malformed/injected handoff payload | Corrupted reviewer reasoning | Strict Pydantic `HandoffPayload` with `extra="forbid"`; invalid payloads quarantined before reviewer runs |
| Over-confident terse persona output | False "zero-risk" compliance approval | Banned-phrase validator + uncertainty checklist + post-mitigation re-validation (`mitigation_failed` if still unsafe) |
| Secret leakage in code or traces | Credential exposure | Env-only API keys, ephemeral fallback `AUTH_SECRET_KEY`, regex + explicit-secret trace redaction, automated source scan test |
| Privilege escalation in RBAC | Unauthorized module/run access | Server-side `require_permission(...)` dependencies, cross-role `run.task_type` access checks, self-signup excludes `admin` |
