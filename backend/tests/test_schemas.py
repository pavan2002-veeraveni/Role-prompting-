import pytest
from pydantic import ValidationError

from app.domain.schemas import (
    FailureDemoRequest,
    HandoffPayload,
    IsolationRunRequest,
    PersonaCreate,
    PersonaUpdate,
    TaskRunRequest,
)


def test_persona_create_valid_and_trims_constraints():
    persona = PersonaCreate(
        key="security_lead-1",
        display_name="Security Lead",
        objective="Evaluate security posture before rollout.",
        tone="Direct, analytical",
        hard_constraints=["  Cite controls  ", "", "   ", "State open risks"],
    )
    assert persona.hard_constraints == ["Cite controls", "State open risks"]
    assert persona.enabled is True


@pytest.mark.parametrize("bad_key", ["a", "InvalidKey", "has space", "bad/key", "key!"])
def test_persona_create_rejects_invalid_keys(bad_key):
    with pytest.raises(ValidationError):
        PersonaCreate(
            key=bad_key,
            display_name="Valid Name",
            objective="Valid objective string.",
            tone="Calm",
            hard_constraints=["One rule"],
        )


def test_persona_create_rejects_whitespace_only_constraints():
    with pytest.raises(ValidationError, match="non-empty hard constraint"):
        PersonaCreate(
            key="valid_key",
            display_name="Valid Name",
            objective="Valid objective string.",
            tone="Calm",
            hard_constraints=["   ", ""],
        )


def test_persona_update_allows_partial_fields():
    upd = PersonaUpdate(enabled=False)
    assert upd.model_dump(exclude_unset=True) == {"enabled": False}


def test_task_run_request_bounds():
    ok = TaskRunRequest(input_text="Explain bounded retries.")
    assert ok.token_budget == 2500

    with pytest.raises(ValidationError):
        TaskRunRequest(input_text="hi")
    with pytest.raises(ValidationError):
        TaskRunRequest(input_text="Valid prompt text", token_budget=50)
    with pytest.raises(ValidationError):
        TaskRunRequest(input_text="Valid prompt text", token_budget=20000)


def test_isolation_and_failure_request_defaults():
    iso = IsolationRunRequest(input_text="Check isolation controls.")
    assert iso.secret_marker == "SECRET-MARKER-ALPHA-77"
    with pytest.raises(ValidationError):
        IsolationRunRequest(input_text="Check isolation controls.", secret_marker="abc")

    fail_req = FailureDemoRequest(input_text="Audit release readiness.")
    assert fail_req.apply_mitigation is True


def test_handoff_payload_validation_rules():
    valid = HandoffPayload(
        task="Evaluate session isolation controls.",
        findings=["Sessions do not share messages."],
        evidence_refs=["trace:1"],
        confidence=0.85,
    )
    assert valid.schema_version == "1.0"
    assert valid.uncertainty == []
    assert valid.open_questions == []
    assert valid.unsupported_claim_flags == []

    # Invalid schema version
    with pytest.raises(ValidationError):
        HandoffPayload.model_validate(
            {
                "schema_version": "2.0",
                "task": "Evaluate session isolation controls.",
                "findings": ["ok"],
                "evidence_refs": ["ref:1"],
                "confidence": 0.5,
            }
        )

    # Confidence out of [0.0, 1.0]
    with pytest.raises(ValidationError):
        HandoffPayload.model_validate(
            {
                "task": "Evaluate session isolation controls.",
                "findings": ["ok"],
                "evidence_refs": ["ref:1"],
                "confidence": 1.2,
            }
        )
