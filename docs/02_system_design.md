# 02 — System Design & Architecture

## 1. High-Level Architecture
```mermaid
flowchart LR
    User["Browser / Client"] -->|"HTTP :5177"| Nginx["Frontend Container (Nginx Unprivileged :8080)"]
    Nginx -->|"Static SPA /assets"| SPA["React 18 + TypeScript + CSS"]
    Nginx -->|"Proxy /api/*"| API["FastAPI Container (Uvicorn :8000, non-root)"]
    CLI["CLI Runner (scripts.run_tasks)"] --> Runner["BoundedRunner Service"]
    API --> Auth["RBAC & Token Verification (deps.py / security.py)"]
    Auth --> Runner
    Runner --> Provider["Provider Factory"]
    Provider --> Mock["DeterministicMockProvider"]
    Provider --> OpenAI["OpenAIProvider (httpx -> OpenAI API)"]
    API --> DB[("PostgreSQL 16 :5432 (host :5433)")]
    Runner --> DB
```

## 2. Database Entity-Relationship Diagram
```mermaid
erDiagram
    USERS {
        string id PK
        string username UK
        string email UK
        string display_name
        string role
        string password_hash
        boolean enabled
        datetime created_at
        datetime updated_at
    }
    PERSONAS {
        string id PK
        string key UK
        string display_name
        text objective
        string tone
        json hard_constraints
        int version
        boolean enabled
        datetime created_at
        datetime updated_at
    }
    RUNS {
        string id PK
        string task_type
        text input_text
        string provider_mode
        string status
        datetime started_at
        datetime ended_at
        int total_steps
        int retry_count
        int token_budget
        int tokens_used
        json aggregate_metrics
        json result_payload
        text error_summary
        string created_by_user_id
        string created_by_role
    }
    AGENT_SESSIONS {
        string id PK
        string run_id FK
        string persona_key
        int persona_version
        json history_summary
        string status
        datetime created_at
    }
    HANDOFFS {
        string id PK
        string run_id FK
        string producer_role
        string consumer_role
        string schema_version
        json payload
        string validation_status
        json validation_errors
        datetime created_at
    }
    FAILURE_RECORDS {
        string id PK
        string run_id FK
        string persona_key
        text expected_behavior
        text observed_behavior
        text accuracy_impact
        text mitigation
        string followup_validation
        datetime created_at
    }
    TRACE_EVENTS {
        string id PK
        string run_id FK
        string correlation_id
        string event_type
        int step
        string role
        string session_id
        datetime timestamp
        float duration_ms
        string provider
        string model
        int retry_number
        int tokens_estimate
        json safe_summary
        string validation_status
        string error_category
    }

    RUNS ||--o{ AGENT_SESSIONS : "creates"
    RUNS ||--o{ HANDOFFS : "records"
    RUNS ||--o{ FAILURE_RECORDS : "logs"
    RUNS ||--o{ TRACE_EVENTS : "emits"
```

## 3. Role-Based Access Control (RBAC) Matrix
Enforced centrally in `backend/app/security.py` and checked on every protected API endpoint via `require_permission(...)` and `_assert_run_access(...)`.

| Role | Allowed UI Modules | Allowed Permissions | Cross-Role Run Read |
|---|---|---|---|
| `admin` | `personas`, `delta`, `isolation`, `handoff`, `failure`, `traces`, `users` | All permissions including `personas:write` & `users:manage` | All run types |
| `teacher` | `personas`, `delta`, `traces` | `personas:read`, `runs:behavior_delta`, `traces:read` | `behavior_delta` only |
| `auditor` | `personas`, `isolation`, `failure`, `traces` | `personas:read`, `runs:isolation`, `runs:failure_demo`, `traces:read` | `isolation`, `failure_demo` only |
| `planner` | `personas`, `delta`, `handoff`, `traces` | `personas:read`, `runs:behavior_delta`, `runs:handoff`, `traces:read` | `behavior_delta`, `handoff` only |

## 4. Structured Handoff & Quarantine Sequence
```mermaid
sequenceDiagram
    participant Client
    participant API as FastAPI Route
    participant Runner as BoundedRunner
    participant Res as Researcher Session
    participant Gate as HandoffPayload v1.0 Gate
    participant Rev as Reviewer Session
    participant DB as PostgreSQL

    Client->>API: POST /api/v1/runs/handoff (Bearer token)
    API->>Runner: run_handoff(input_text, token_budget)
    Runner->>Res: _call_with_guards(role="researcher")
    Res-->>Runner: JSON text (or invalid payload)
    Runner->>Gate: model_validate(parsed) [extra="forbid"]
    alt Valid schema v1.0
        Gate-->>Runner: Validated HandoffPayload
        Runner->>DB: Save Handoff(status="valid")
        Runner->>Rev: _call_with_guards(validated JSON only)
        Rev-->>Runner: Reviewer disposition
        Runner->>DB: Save Run(status="completed") + TraceEvents
    else Validation failure / malformed JSON
        Gate--xRunner: ValidationError / JSONDecodeError
        Runner->>DB: Save Handoff(status="quarantined")
        Runner->>DB: Save TraceEvent(handoff_quarantined, VALIDATION_ERROR)
        Runner->>DB: Save Run(status="quarantined")
    end
    Runner-->>Client: RunOut JSON
```

## 5. Guardrail Execution Pipeline (`_call_with_guards`)
Every model call executes inside this ordered safety envelope:
1. **Run Deadline (`RUN_DEADLINE_SECONDS`)** — checks monotonic clock; emits `deadline_exceeded` / `RUN_DEADLINE`.
2. **Pre-Call Input Budget** — estimates input tokens (`chars // 4`); refuses before making any API hop (`BUDGET_EXCEEDED`).
3. **Step Limit (`MAX_STEPS_PER_RUN`)** — hard cap; emits `limit_reached` / `STEP_LIMIT` with `"Step limit reached."`.
4. **Per-Call Timeout (`PER_CALL_TIMEOUT_SECONDS`)** — wraps provider in `asyncio.wait_for`.
5. **Retry with Exponential Backoff (`MAX_RETRIES`)** — retries `TransientProviderError` and `TimeoutError` with `min(0.05 * 2^attempt, 0.5)` seconds backoff, logging `backoff_seconds` and `timeout_seconds`.
6. **Post-Call Token Budget** — rejects responses exceeding remaining run budget (`BUDGET_EXCEEDED`).
7. **Output Validation** — rejects empty/non-text or `> MAX_OUTPUT_CHARS` outputs (`output_quarantined` / `OUTPUT_VALIDATION_ERROR`).
8. **Trace Redaction** — runs `redact_obj(...)` on every trace `safe_summary` before DB persistence.

## 6. Security Design
- **Password Storage:** `scrypt` (`N=16384, r=8, p=1`, random 16-byte salt per user) with `hmac.compare_digest`.
- **Token Integrity:** Stateless HMAC-SHA256 tokens validated with `hmac.compare_digest`, checking `typ == "access"`, `sub`, and `exp`.
- **Privilege Escalation Prevention:** Self-registration schema allows only `teacher | auditor | planner`; Admins cannot disable or demote their own account.
- **Container Hardening:** Multi-stage builds, non-root runtime users (`appuser` UID 10001 and `nginx`), `no-new-privileges:true`, isolated Docker bridge network, security headers in Nginx, and Trivy scanning in CI.
