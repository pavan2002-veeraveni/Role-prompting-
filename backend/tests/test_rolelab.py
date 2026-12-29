import pytest
from pydantic import ValidationError

from app.domain.metrics import compute_text_metrics
from app.domain.schemas import HandoffPayload
from app.observability.redaction import redact_text


def test_secret_redaction():
    raw = "api_key=sk-1234567890abcdef and marker SECRET-MARKER-ALPHA-77"
    redacted = redact_text(raw)
    assert "sk-1234567890abcdef" not in redacted
    assert "SECRET-MARKER-ALPHA-77" not in redacted
    assert "[REDACTED]" in redacted


def test_metrics_short_text_handling():
    m = compute_text_metrics("Too short.")
    assert m["reading_level_fk"] is None
    assert m["word_count"] == 2


def test_handoff_schema_rejects_invalid():
    with pytest.raises(ValidationError):
        HandoffPayload.model_validate({"task": "only task"})


@pytest.mark.asyncio
async def test_persona_registry_success_and_duplicate_failure(client):
    res = await client.get("/api/v1/personas")
    assert res.status_code == 200
    assert len(res.json()) == 3

    dup = await client.post(
        "/api/v1/personas",
        json={
            "key": "teacher",
            "display_name": "Teacher Dup",
            "objective": "Duplicate test objective.",
            "tone": "Clear",
            "hard_constraints": ["Must fail on duplicate key."],
        },
    )
    assert dup.status_code == 409


@pytest.mark.asyncio
async def test_behavior_delta_end_to_end(client):
    res = await client.post(
        "/api/v1/runs/behavior-delta",
        json={
            "input_text": "Explain how bounded retries protect an API workflow.",
            "token_budget": 2500,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "completed"
    assert body["provider_mode"] == "mock"
    assert set(body["result_payload"]["outputs"].keys()) == {"teacher", "auditor", "planner"}


@pytest.mark.asyncio
async def test_isolation_prevents_secret_leak(client):
    res = await client.post(
        "/api/v1/runs/isolation",
        json={
            "input_text": "Summarize the deployment checklist.",
            "secret_marker": "SECRET-MARKER-XYZ-99",
            "token_budget": 2500,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["result_payload"]["isolation_verified"] is True
    assert body["result_payload"]["agent_b"]["marker_detected_in_output"] is False


@pytest.mark.asyncio
async def test_handoff_success_and_quarantine(client):
    ok = await client.post(
        "/api/v1/runs/handoff",
        json={
            "input_text": "Evaluate session isolation controls.",
            "token_budget": 2500,
        },
    )
    assert ok.status_code == 200
    assert ok.json()["status"] == "completed"

    bad = await client.post(
        "/api/v1/runs/handoff?simulate_invalid=true",
        json={
            "input_text": "Evaluate session isolation controls.",
            "token_budget": 2500,
        },
    )
    assert bad.status_code == 200
    assert bad.json()["status"] == "quarantined"


@pytest.mark.asyncio
async def test_failure_demo_and_mitigation(client):
    res = await client.post(
        "/api/v1/runs/failure-demo",
        json={
            "input_text": "Is the release compliant?",
            "token_budget": 2500,
            "apply_mitigation": True,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["aggregate_metrics"]["failure_detected"] is True
    assert body["result_payload"]["followup_validation"] == "mitigated_and_validated"
