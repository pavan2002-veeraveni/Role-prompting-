# 02 — System Design

## 1. High-Level Architecture
```mermaid
flowchart LR
  User["Browser User"] --> Nginx["Frontend Container<br/>Nginx Unprivileged (:8080 -> :5177)"]
  Nginx -->|"Static SPA /assets/*"| UI["React 18 + TypeScript UI"]
  Nginx -->|"/api/* Reverse Proxy"| API["FastAPI Backend (:8000 -> :8007)"]
  API --> Auth["RBAC & Token Guard<br/>(scrypt + HMAC-SHA256)"]
  API --> Runner["BoundedRunner<br/>(Limits, Timeouts, Retries, Budget, Validation)"]
  Runner --> Redact["Redaction Engine<br/>(Regex + Explicit Secrets)"]
  Runner --> Factory{"Provider Factory"}
  Factory -->|"mock (default)"| Mock["DeterministicMockProvider"]
  Factory -->|"openai + API key"| OpenAI["OpenAIProvider (httpx)"]
  API --> DB[("PostgreSQL 16 (:5432 -> :5433)<br/>or SQLite locally")]
```

## 2. Database Schema (ER Diagram)
Managed with SQLAlchemy 2.0 ORM and Alembic migrations (`0001_initial_schema` → `0002_add_users_and_rbac`):

```mermaid
erDiagram
  users {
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

  personas {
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

  runs {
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

  agent_sessions {
    string id PK
    string run_id FK
    string persona_key
    int persona_version
    json history_summary
    string status
    datetime created_at
  }

  handoffs {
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

  failure_records {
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

  trace_events {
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

  runs ||--o{ agent_sessions : "owns"
  runs ||--o{ handoffs : "records"
  runs ||--o{ failure_records : "logs"
  runs ||--o{ trace_events : "emits"
```

## 3. Core Multi-Agent Sequence (Handoff & Quarantine)
```mermaid
sequenceDiagram
  participant Client as React UI / CLI
  participant API as FastAPI Route (RBAC)
  participant Runner as BoundedRunner
  participant Res as Researcher Session
  participant Gate as Pydantic HandoffPayload v1.0
  participant Rev as Reviewer Session
  participant DB as Postgres / SQLite

  Client->>API: POST /api/v1/runs/handoff (Bearer token)
  API->>Runner: run_handoff(input_text, budget, simulate_invalid)
  Runner->>Res: Isolated messages (no prior history)
  Res-->>Runner: JSON string
  Runner->>Gate: model_validate(parsed) [extra=forbid]
  alt Valid Payload
    Gate-->>Runner: HandoffPayload v1.0
    Runner->>DB: Save Handoff(validation_status="valid")
    Runner->>Rev: Isolated messages (validated handoff only)
    Rev-->>Runner: Reviewer disposition
    Runner->>DB: Save Run(status="completed") + TraceEvents
  else Invalid / Malformed / Extra Field
    Gate-->>Runner: ValidationError
    Runner->>DB: Save Handoff(validation_status="quarantined")
    Runner->>DB: Emit TraceEvent(handoff_quarantined, VALIDATION_ERROR)
    Runner->>DB: Save Run(status="quarantined") — Reviewer NOT called
  end
```

## 4. Role-Based Access Control (RBAC) Design
- **Authentication:** `scrypt` (`N=16384, r=8, p=1`, random 16-byte salt) + constant-time `hmac.compare_digest` verification; HMAC-SHA256 signed bearer tokens with `sub`, `username`, `role`, `typ="access"`, `iat`, `exp`.
- **Authorization Matrix (enforced on API & UI):**

| Role | Allowed Modules | Permissions |
|---|---|---|
| `admin` | `personas`, `delta`, `isolation`, `handoff`, `failure`, `traces`, `users` | `personas:read/write`, all `runs:*`, `traces:read`, `users:manage` |
| `teacher` | `personas`, `delta`, `traces` | `personas:read`, `runs:behavior_delta`, `traces:read` |
| `auditor` | `personas`, `isolation`, `failure`, `traces` | `personas:read`, `runs:isolation`, `runs:failure_demo`, `traces:read` |
| `planner` | `personas`, `delta`, `handoff`, `traces` | `personas:read`, `runs:behavior_delta`, `runs:handoff`, `traces:read` |

- **Cross-Role Run Protection:** Reading `/runs/{id}`, `/runs/{id}/traces`, or `/runs/{id}/evidence` checks `TASK_TYPE_PERMISSION[run.task_type]` so users cannot inspect runs belonging to unauthorized modules (`403 Forbidden`).

## 5. REST API Contract (`/api/v1`)
| Method | Endpoint | Auth / Permission | Purpose |
|---|---|---|---|
| `GET` | `/health` | Public | Liveness + active `provider_mode` |
| `POST` | `/auth/login` | Public | Authenticate by username or email |
| `POST` | `/auth/register` | Public | Self-register (`teacher`, `auditor`, or `planner` only) |
| `GET` | `/auth/me` | Authenticated | Current profile, `allowed_modules`, `permissions` |
| `POST` | `/auth/logout` | Authenticated | Stateless sign-out acknowledgement |
| `GET` | `/users` | `users:manage` (`admin`) | List users (never exposes `password_hash`) |
| `POST` | `/users` | `users:manage` (`admin`) | Create user with any role |
| `PATCH` | `/users/{user_id}` | `users:manage` (`admin`) | Update user (prevents self-disable / self-demote) |
| `GET` | `/personas` | `personas:read` | List registered personas ordered by `key` |
| `POST` | `/personas` | `personas:write` (`admin`) | Create versioned persona (`409` duplicate key) |
| `PATCH` | `/personas/{id}` | `personas:write` (`admin`) | Partial update + increments `version` |
| `POST` | `/runs/behavior-delta` | `runs:behavior_delta` | Compare all enabled personas |
| `POST` | `/runs/isolation` | `runs:isolation` | Verify Agent A / Agent B marker isolation |
| `POST` | `/runs/handoff` | `runs:handoff` | Validated handoff (`?simulate_invalid=true` to quarantine) |
| `POST` | `/runs/failure-demo` | `runs:failure_demo` | Reproduce failure & re-validate mitigation |
| `GET` | `/runs/{run_id}` | Task permission | Fetch run summary & payload |
| `GET` | `/runs/{run_id}/traces` | `traces:read` + task perm | Ordered redacted `TraceEvent` list |
| `GET` | `/runs/{run_id}/evidence` | `traces:read` + task perm | Evidence envelope + mock-mode caveat |

## 6. Frontend Design System
- Pure CSS custom properties (`:root` design tokens) in `frontend/src/styles.css` — zero heavy UI framework dependencies.
- Visual panels replace raw JSON dumps (persona cards, pairwise delta matrix, isolation barrier diagram, handoff pipeline track, confidence meter, before/after failure comparison, filterable trace timeline) with collapsible `View raw JSON` drawers on every result.
- Full responsive layout down to mobile viewports (`1024px`, `900px`, `780px`, `640px` breakpoints).
