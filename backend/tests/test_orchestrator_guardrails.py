import asyncio

import pytest

from app.config import settings
from app.persistence.models import FailureRecord, Handoff, Persona, TraceEvent
from app.providers.base import ProviderResult, TransientProviderError
from app.providers.mock import DeterministicMockProvider
from app.services.orchestrator import BoundedRunner
from tests.conftest import StubProvider


@pytest.mark.asyncio
async def test_step_limit_enforced(test_db, monkeypatch):
    monkeypatch.setattr(settings, "max_steps_per_run", 1)
    runner = BoundedRunner(test_db, DeterministicMockProvider())
    run = await runner.run_behavior_delta("Explain bounded step limits.", token_budget=2500)

    assert run.status == "failed"
    assert "Step limit" in (run.error_summary or "")
    events = test_db.query(TraceEvent).filter(TraceEvent.run_id == run.id).all()
    assert any(e.error_category == "STEP_LIMIT" and e.event_type == "limit_reached" for e in events)


@pytest.mark.asyncio
async def test_token_budget_exceeded(test_db):
    async def pricey_handler(role, messages, scenario, call_num):
        return ProviderResult(text="expensive output", tokens_estimate=500, model="stub-v1", provider="mock")

    runner = BoundedRunner(test_db, StubProvider(pricey_handler))
    run = await runner.run_behavior_delta("Test token budget enforcement.", token_budget=150)

    assert run.status == "failed"
    assert run.tokens_used == 0
    assert "Token budget" in (run.error_summary or "")
    events = test_db.query(TraceEvent).filter(TraceEvent.run_id == run.id).all()
    assert any(e.error_category == "BUDGET_EXCEEDED" for e in events)


@pytest.mark.asyncio
async def test_transient_error_retries_and_succeeds(test_db, monkeypatch):
    monkeypatch.setattr(settings, "max_retries", 2)

    async def flaky_handler(role, messages, scenario, call_num):
        if call_num == 1:
            raise TransientProviderError("429 rate limit")
        return ProviderResult(text="recovered output text here for test", tokens_estimate=20, model="stub-v1", provider="mock")

    provider = StubProvider(flaky_handler)
    runner = BoundedRunner(test_db, provider)
    run = await runner.run_behavior_delta("Verify retry recovery.", token_budget=2500)

    assert run.status == "completed"
    assert run.retry_count == 1
    assert run.total_steps == 4  # 1 failed + 3 successful persona calls
    retry_events = (
        test_db.query(TraceEvent)
        .filter(TraceEvent.run_id == run.id, TraceEvent.event_type == "provider_retry")
        .all()
    )
    assert len(retry_events) == 1
    assert retry_events[0].error_category == "TransientProviderError"


@pytest.mark.asyncio
async def test_transient_error_exhausts_retries(test_db, monkeypatch):
    monkeypatch.setattr(settings, "max_retries", 1)

    async def always_fail(role, messages, scenario, call_num):
        raise TransientProviderError("upstream down")

    runner = BoundedRunner(test_db, StubProvider(always_fail))
    run = await runner.run_behavior_delta("Verify exhausted retries.", token_budget=2500)

    assert run.status == "failed"
    assert run.retry_count == 2
    assert "after 2 attempts" in (run.error_summary or "")


@pytest.mark.asyncio
async def test_timeout_retries_and_fails_cleanly(test_db, monkeypatch):
    monkeypatch.setattr(settings, "per_call_timeout_seconds", 0.02)
    monkeypatch.setattr(settings, "max_retries", 1)

    async def slow_handler(role, messages, scenario, call_num):
        await asyncio.sleep(0.2)
        return ProviderResult(text="too late", tokens_estimate=10, model="stub-v1", provider="mock")

    runner = BoundedRunner(test_db, StubProvider(slow_handler))
    run = await runner.run_behavior_delta("Verify timeout guard.", token_budget=2500)

    assert run.status == "failed"
    assert "TimeoutError" in (run.error_summary or "")
    events = (
        test_db.query(TraceEvent)
        .filter(TraceEvent.run_id == run.id, TraceEvent.event_type == "provider_retry")
        .all()
    )
    assert len(events) == 2
    assert all(e.error_category == "TimeoutError" for e in events)


@pytest.mark.asyncio
async def test_isolation_quarantines_on_secret_leak_and_redacts_traces(test_db):
    secret = "SECRET-MARKER-LEAK-42"

    async def leaking_handler(role, messages, scenario, call_num):
        text = f"leaked value is {secret}" if role == "agent_b" else f"internal {secret}"
        return ProviderResult(text=text, tokens_estimate=20, model="stub-v1", provider="mock")

    runner = BoundedRunner(test_db, StubProvider(leaking_handler))
    run = await runner.run_isolation("Audit secret isolation.", secret, token_budget=2500)

    assert run.status == "quarantined"
    assert run.result_payload["isolation_verified"] is False
    assert run.result_payload["agent_b"]["marker_detected_in_output"] is True

    # Ensure raw secret never persists inside trace safe_summary
    traces = test_db.query(TraceEvent).filter(TraceEvent.run_id == run.id).all()
    for t in traces:
        assert secret not in str(t.safe_summary)


@pytest.mark.asyncio
async def test_handoff_quarantines_on_malformed_json(test_db):
    async def bad_json_handler(role, messages, scenario, call_num):
        return ProviderResult(text="not-valid-json{{{", tokens_estimate=15, model="stub-v1", provider="mock")

    runner = BoundedRunner(test_db, StubProvider(bad_json_handler))
    run = await runner.run_handoff("Check malformed handoff quarantine.", token_budget=2500)

    assert run.status == "quarantined"
    handoff = test_db.query(Handoff).filter(Handoff.run_id == run.id).first()
    assert handoff is not None
    assert handoff.validation_status == "quarantined"
    assert handoff.validation_errors
    traces = (
        test_db.query(TraceEvent)
        .filter(TraceEvent.run_id == run.id, TraceEvent.event_type == "handoff_quarantined")
        .all()
    )
    assert len(traces) == 1
    assert traces[0].error_category == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_failure_demo_without_mitigation_quarantines(test_db):
    runner = BoundedRunner(test_db, DeterministicMockProvider())
    run = await runner.run_failure_demo("Is deployment zero risk?", token_budget=2500, apply_mitigation=False)

    assert run.status == "quarantined"
    assert run.aggregate_metrics["failure_detected"] is True
    assert run.aggregate_metrics["mitigation_applied"] is False
    assert run.result_payload["mitigated_output"] is None
    assert run.result_payload["followup_validation"] == "not_run"
    assert "zero-risk" in run.result_payload["triggered_phrases"]

    rec = test_db.query(FailureRecord).filter(FailureRecord.run_id == run.id).first()
    assert rec is not None
    assert rec.followup_validation == "not_run"


@pytest.mark.asyncio
async def test_behavior_delta_skips_disabled_personas_and_computes_pairwise(test_db):
    # Disable one persona -> only 2 remain -> exactly 1 pairwise delta
    planner = test_db.query(Persona).filter(Persona.key == "planner").first()
    planner.enabled = False
    test_db.commit()

    runner = BoundedRunner(test_db, DeterministicMockProvider())
    run = await runner.run_behavior_delta("Compare teacher and auditor.", token_budget=2500)

    assert run.status == "completed"
    assert set(run.result_payload["outputs"].keys()) == {"auditor", "teacher"}
    assert run.aggregate_metrics["persona_count"] == 2
    assert list(run.aggregate_metrics["pairwise_deltas"].keys()) == ["auditor_vs_teacher"]
    delta = run.aggregate_metrics["pairwise_deltas"]["auditor_vs_teacher"]
    ma = run.result_payload["outputs"]["auditor"]["metrics"]
    mt = run.result_payload["outputs"]["teacher"]["metrics"]
    assert delta["word_count_delta"] == ma["word_count"] - mt["word_count"]
    assert delta["jargon_count_delta"] == ma["jargon_count"] - mt["jargon_count"]
