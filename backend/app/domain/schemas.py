from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PersonaCreate(BaseModel):
    key: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9_-]+$")
    display_name: str = Field(..., min_length=2, max_length=120)
    objective: str = Field(..., min_length=5, max_length=500)
    tone: str = Field(..., min_length=3, max_length=200)
    hard_constraints: list[str] = Field(..., min_length=1, max_length=10)
    enabled: bool = True

    @field_validator("hard_constraints")
    @classmethod
    def validate_constraints(cls, v: list[str]) -> list[str]:
        cleaned = [item.strip() for item in v if item.strip()]
        if not cleaned:
            raise ValueError("At least one non-empty hard constraint is required.")
        return cleaned


class PersonaUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=120)
    objective: str | None = Field(default=None, min_length=5, max_length=500)
    tone: str | None = Field(default=None, min_length=3, max_length=200)
    hard_constraints: list[str] | None = Field(default=None, min_length=1, max_length=10)
    enabled: bool | None = None

    @field_validator("hard_constraints")
    @classmethod
    def validate_constraints(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        cleaned = [item.strip() for item in v if item.strip()]
        if not cleaned:
            raise ValueError("At least one non-empty hard constraint is required.")
        return cleaned


class PersonaOut(BaseModel):
    id: str
    key: str
    display_name: str
    objective: str
    tone: str
    hard_constraints: list[str]
    version: int
    enabled: bool
    created_at: datetime
    updated_at: datetime


class TaskRunRequest(BaseModel):
    input_text: str = Field(..., min_length=5, max_length=4000)
    token_budget: int = Field(default=2500, ge=100, le=10000)


class IsolationRunRequest(TaskRunRequest):
    secret_marker: str = Field(default="SECRET-MARKER-ALPHA-77", min_length=4, max_length=100)


class FailureDemoRequest(TaskRunRequest):
    apply_mitigation: bool = True


class HandoffPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.0"] = "1.0"
    task: str = Field(..., min_length=5, max_length=500)
    findings: list[str] = Field(..., min_length=1, max_length=10)
    evidence_refs: list[str] = Field(..., min_length=1, max_length=10)
    confidence: float = Field(..., ge=0.0, le=1.0)
    uncertainty: list[str] = Field(default_factory=list, max_length=10)
    open_questions: list[str] = Field(default_factory=list, max_length=10)
    unsupported_claim_flags: list[str] = Field(default_factory=list, max_length=10)


class RunOut(BaseModel):
    id: str
    task_type: str
    input_text: str
    provider_mode: str
    status: str
    started_at: datetime
    ended_at: datetime | None
    total_steps: int
    retry_count: int
    token_budget: int
    tokens_used: int
    aggregate_metrics: dict[str, Any]
    result_payload: dict[str, Any]
    error_summary: str | None
    created_by_user_id: str | None = None
    created_by_role: str | None = None


class TraceEventOut(BaseModel):
    id: str
    run_id: str
    correlation_id: str
    event_type: str
    step: int
    role: str | None
    session_id: str | None
    timestamp: datetime
    duration_ms: float
    provider: str | None
    model: str | None
    retry_number: int
    tokens_estimate: int
    safe_summary: dict[str, Any]
    validation_status: str | None
    error_category: str | None


# ---------------------------------------------------------------------------
# Auth & RBAC schemas
# ---------------------------------------------------------------------------
class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$")
    email: str = Field(..., min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    display_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    # Self-registration strictly forbids privilege escalation to "admin".
    role: Literal["teacher", "auditor", "planner"] = "teacher"


class UserCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$")
    email: str = Field(..., min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    display_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    role: Literal["admin", "teacher", "auditor", "planner"]
    enabled: bool = True


class UserUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=120)
    role: Literal["admin", "teacher", "auditor", "planner"] | None = None
    enabled: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserOut(BaseModel):
    id: str
    username: str
    email: str
    display_name: str
    role: Literal["admin", "teacher", "auditor", "planner"]
    enabled: bool
    created_at: datetime
    updated_at: datetime


class AuthUserProfile(UserOut):
    allowed_modules: list[str]
    permissions: list[str]


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: AuthUserProfile
