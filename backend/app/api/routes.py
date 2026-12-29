from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.domain.schemas import (
    FailureDemoRequest,
    IsolationRunRequest,
    PersonaCreate,
    PersonaOut,
    PersonaUpdate,
    RunOut,
    TaskRunRequest,
    TraceEventOut,
)
from app.persistence.db import get_db
from app.persistence.models import Persona, Run, TraceEvent, User
from app.providers.factory import get_provider
from app.security import TASK_TYPE_PERMISSION, has_permission
from app.services.orchestrator import BoundedRunner

router = APIRouter(prefix="/api/v1")


def _assert_run_access(run: Run, user: User) -> None:
    required_perm = TASK_TYPE_PERMISSION.get(run.task_type)
    if required_perm and not has_permission(user.role, required_perm):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{user.role}' cannot access '{run.task_type}' runs.",
        )


@router.get("/health")
def health():
    provider = get_provider()
    return {"status": "ok", "provider_mode": provider.mode}


@router.get("/personas", response_model=list[PersonaOut])
def list_personas(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("personas:read")),
):
    return db.query(Persona).order_by(Persona.key).all()


@router.post("/personas", response_model=PersonaOut, status_code=201)
def create_persona(
    payload: PersonaCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("personas:write")),
):
    existing = db.query(Persona).filter(Persona.key == payload.key).first()
    if existing:
        raise HTTPException(status_code=409, detail="Persona key already exists.")
    persona = Persona(**payload.model_dump(), version=1)
    db.add(persona)
    db.commit()
    db.refresh(persona)
    return persona


@router.patch("/personas/{persona_id}", response_model=PersonaOut)
def update_persona(
    persona_id: str,
    payload: PersonaUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("personas:write")),
):
    persona = db.query(Persona).filter(Persona.id == persona_id).first()
    if not persona:
        raise HTTPException(status_code=404, detail="Persona not found.")
    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(persona, k, v)
    persona.version += 1
    db.commit()
    db.refresh(persona)
    return persona


@router.post("/runs/behavior-delta", response_model=RunOut)
async def run_behavior_delta(
    req: TaskRunRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("runs:behavior_delta")),
):
    runner = BoundedRunner(db, get_provider(), actor_user_id=current_user.id, actor_role=current_user.role)
    return await runner.run_behavior_delta(req.input_text, req.token_budget)


@router.post("/runs/isolation", response_model=RunOut)
async def run_isolation(
    req: IsolationRunRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("runs:isolation")),
):
    runner = BoundedRunner(db, get_provider(), actor_user_id=current_user.id, actor_role=current_user.role)
    return await runner.run_isolation(req.input_text, req.secret_marker, req.token_budget)


@router.post("/runs/handoff", response_model=RunOut)
async def run_handoff(
    req: TaskRunRequest,
    simulate_invalid: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("runs:handoff")),
):
    runner = BoundedRunner(db, get_provider(), actor_user_id=current_user.id, actor_role=current_user.role)
    return await runner.run_handoff(req.input_text, req.token_budget, simulate_invalid=simulate_invalid)


@router.post("/runs/failure-demo", response_model=RunOut)
async def run_failure_demo(
    req: FailureDemoRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("runs:failure_demo")),
):
    runner = BoundedRunner(db, get_provider(), actor_user_id=current_user.id, actor_role=current_user.role)
    return await runner.run_failure_demo(req.input_text, req.token_budget, apply_mitigation=req.apply_mitigation)


@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = db.query(Run).filter(Run.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    _assert_run_access(run, current_user)
    return run


@router.get("/runs/{run_id}/traces", response_model=list[TraceEventOut])
def get_run_traces(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("traces:read")),
):
    run = db.query(Run).filter(Run.id == run_id).first()
    if run:
        _assert_run_access(run, current_user)
    return (
        db.query(TraceEvent)
        .filter(TraceEvent.run_id == run_id)
        .order_by(TraceEvent.step, TraceEvent.timestamp)
        .all()
    )


@router.get("/runs/{run_id}/evidence")
def get_run_evidence(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("traces:read")),
):
    run = db.query(Run).filter(Run.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    _assert_run_access(run, current_user)
    traces = (
        db.query(TraceEvent)
        .filter(TraceEvent.run_id == run_id)
        .order_by(TraceEvent.step, TraceEvent.timestamp)
        .all()
    )
    return {
        "run_id": run.id,
        "task_type": run.task_type,
        "provider_mode": run.provider_mode,
        "status": run.status,
        "created_by_role": run.created_by_role,
        "note": "Mock-mode outputs are deterministic fixtures and do not prove live LLM accuracy.",
        "trace_count": len(traces),
        "traces": [
            {
                "step": t.step,
                "event_type": t.event_type,
                "role": t.role,
                "session_id": t.session_id,
                "duration_ms": t.duration_ms,
                "validation_status": t.validation_status,
                "error_category": t.error_category,
                "safe_summary": t.safe_summary,
            }
            for t in traces
        ],
    }
