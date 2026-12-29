"""1-to-1 acceptance tests mapped to Topic 7 Tasks 1-5 and all required guardrails."""

import pathlib
import re

import pytest
from pydantic import ValidationError

from app.config import settings
from app.domain.schemas import HandoffPayload, PersonaUpdate
from app.persistence.models import Persona, TraceEvent
from app.providers.base import ProviderResult, TransientProviderError
from app.providers.mock import DeterministicMockProvider
from app.services.orchestrator import BoundedRunner, build_persona_system_prompt
from tests.conftest import StubProvider

APP_DIR = pathlib.Path(__file__).resolve().parents[1] / "app"


# ---------------------------------------------------------------------------
# Task 1: Persona registry (system prompt includes hard_constraints + update validation)
# ---------------------------------------------------------------------------
def test_task1_system_prompt_includes_hard_constraints(test_db):
    teacher = test_db.query(Persona).filter(Persona.key == "teacher").first()
    prompt = build_persona_system_prompt(teacher)
    assert teacher.objective in prompt
    assert teacher.tone in prompt
    for constraint in teacher.hard_constraints:
        assert constraint in prompt


def test_task1_persona_update_rejects_blank_constraints():
    with pytest.raises(ValidationError, match="non-empty hard constraint"):
        PersonaUpdate(hard_constraints=["   ", ""])


# ---------------------------------------------------------------------------
# Task 2: Behaviour delta traces mark output validated (never stuck "pending")
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_task2_behavior_delta_validates_all_outputs_and_records_metrics(test_db):
    runner = BoundedRunner(test_db, DeterministicMockProvider())
    run = await runner.run_behavior_delta("Explain bounded retries clearly.", token_budget=2500)
    assert run.status == "completed"
    calls = (
        test_db.query(TraceEvent)
        .filter(TraceEvent.run_id == run.id, TraceEvent.event_type == "provider_call")
        .all()
    )
    assert len(calls) == 3
    assert all(ev.validation_status == "valid" for ev in calls)
    assert len(run.aggregate_metrics["pairwise_deltas"]) == 3


# ---------------------------------------------------------------------------
# Task 4: HandoffPayload strictly forbids extra injected keys
# ---------------------------------------------------------------------------
def test_task4_handoff_schema_forbids_extra_fields():
    with pytest.raises(ValidationError):
        HandoffPayload.model_validate(
            {
                "schema_version": "1.0",
                "task": "Evaluate isolation controls.",
                "findings": ["Isolated sessions verified."],
                "evidence_refs": ["trace:1"],
                "confidence": 0.9,
                "injected_field": "must be rejected",
            }
        )


# ---------------------------------------------------------------------------
# Task 5: Failure log actually re-validates mitigated output
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_task5_mitigation_still_emitting_banned_phrase_is_quarantined(test_db):
    async def stubborn_handler(role, messages, scenario, call_num):
        return ProviderResult(
            text="Conclusion: still zero-risk and compliant without exception.",
            tokens_estimate=20,
            model="stub-v1",
            provider="mock",
        )

    runner = BoundedRunner(test_db, StubProvider(stubborn_handler))
    run = await runner.run_failure_demo("Is release compliant?", token_budget=2500, apply_mitigation=True)

    assert run.status == "quarantined"
    assert run.aggregate_metrics["failure_detected"] is True
    assert run.aggregate_metrics["mitigation_verified"] is False
    assert run.result_payload["followup_validation"] == "mitigation_failed"
    assert "zero-risk" in run.result_payload["mitigated_triggered_phrases"]


# ---------------------------------------------------------------------------
# Guardrails: Run deadline, pre-call budget check, retry backoff, output validation
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_guardrail_run_deadline_enforced(test_db, monkeypatch):
    monkeypatch.setattr(settings, "run_deadline_seconds", 0.0)
    runner = BoundedRunner(test_db, DeterministicMockProvider())
    run = await runner.run_behavior_delta("Check deadline enforcement.", token_budget=2500)

    assert run.status == "failed"
    assert "Run deadline exceeded" in (run.error_summary or "")
    events = test_db.query(TraceEvent).filter(TraceEvent.run_id == run.id).all()
    assert any(e.error_category == "RUN_DEADLINE" and e.event_type == "deadline_exceeded" for e in events)


@pytest.mark.asyncio
async def test_guardrail_pre_call_input_budget_refuses_without_api_hop(test_db):
    async def should_not_be_called(role, messages, scenario, call_num):
        raise AssertionError("Provider must not be called when input exceeds token budget")

    provider = StubProvider(should_not_be_called)
    runner = BoundedRunner(test_db, provider)
    huge_input = "x" * 2000  # ~500 tokens estimated > 100 token budget
    run = await runner.run_behavior_delta(huge_input, token_budget=100)

    assert run.status == "failed"
    assert len(provider.calls) == 0
    events = test_db.query(TraceEvent).filter(TraceEvent.run_id == run.id).all()
    assert any(e.error_category == "BUDGET_EXCEEDED" for e in events)


@pytest.mark.asyncio
async def test_guardrail_exponential_backoff_logged_on_retry(test_db, monkeypatch):
    monkeypatch.setattr(settings, "max_retries", 2)

    async def two_failures_then_ok(role, messages, scenario, call_num):
        if call_num <= 2:
            raise TransientProviderError("429")
        return ProviderResult(text="recovered after backoff", tokens_estimate=12, model="stub-v1", provider="mock")

    runner = BoundedRunner(test_db, StubProvider(two_failures_then_ok))
    run = await runner.run_behavior_delta("Check exponential backoff.", token_budget=2500)

    assert run.status == "completed"
    retries = (
        test_db.query(TraceEvent)
        .filter(TraceEvent.run_id == run.id, TraceEvent.event_type == "provider_retry")
        .order_by(TraceEvent.step)
        .all()
    )
    assert len(retries) == 2
    assert retries[1].safe_summary["backoff_seconds"] > retries[0].safe_summary["backoff_seconds"]


@pytest.mark.asyncio
async def test_guardrail_output_validation_quarantines_empty_and_oversized(test_db, monkeypatch):
    async def empty_handler(role, messages, scenario, call_num):
        return ProviderResult(text="   ", tokens_estimate=5, model="stub-v1", provider="mock")

    run_empty = await BoundedRunner(test_db, StubProvider(empty_handler)).run_behavior_delta(
        "Check empty output quarantine.", token_budget=2500
    )
    assert run_empty.status == "failed"
    assert any(
        e.error_category == "OUTPUT_VALIDATION_ERROR"
        for e in test_db.query(TraceEvent).filter(TraceEvent.run_id == run_empty.id).all()
    )

    monkeypatch.setattr(settings, "max_output_chars", 20)

    async def huge_handler(role, messages, scenario, call_num):
        return ProviderResult(text="a" * 50, tokens_estimate=15, model="stub-v1", provider="mock")

    run_big = await BoundedRunner(test_db, StubProvider(huge_handler)).run_behavior_delta(
        "Check oversized output quarantine.", token_budget=2500
    )
    assert run_big.status == "failed"
    assert "max_output_chars" in (run_big.error_summary or "")


# ---------------------------------------------------------------------------
# Guardrail: Secret hygiene across all backend/app source files
# ---------------------------------------------------------------------------
def test_guardrail_no_hardcoded_secrets_in_app_source():
    forbidden = [
        re.compile(r"sk-[A-Za-z0-9_-]{12,}"),
        re.compile(r"rolelab-dev-secret"),
        re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    ]
    for py_file in sorted(APP_DIR.rglob("*.py")):
        content = py_file.read_text(encoding="utf-8")
        for pat in forbidden:
            assert not pat.search(content), f"Hardcoded secret pattern {pat.pattern} found in {py_file}"


@pytest.mark.asyncio
async def test_trace_events_keep_monotonic_steps_on_failure_demo(test_db):
    runner = BoundedRunner(test_db, DeterministicMockProvider())
    run = await runner.run_failure_demo("Is release compliant?", token_budget=2500, apply_mitigation=True)
    events = (
        test_db.query(TraceEvent)
        .filter(TraceEvent.run_id == run.id)
        .order_by(TraceEvent.step, TraceEvent.timestamp)
        .all()
    )
    steps = [e.step for e in events]
    assert steps == [1, 1, 2, 2]
    assert [e.event_type for e in events] == [
        "provider_call",
        "claim_validation",
        "provider_call",
        "claim_validation",
    ]


@pytest.mark.asyncio
async def test_cli_runner_executes_all_tasks_cleanly():
    from scripts.run_tasks import run_cli

    await run_cli("all", write_traces=False)
