import json

import pytest

from app.config import settings
from app.domain.schemas import HandoffPayload
from app.persistence.models import Persona
from app.persistence.seed import seed_personas
from app.providers.factory import get_provider
from app.providers.mock import DeterministicMockProvider


@pytest.mark.asyncio
async def test_mock_provider_all_personas_and_fallback():
    provider = DeterministicMockProvider()
    user_msg = [{"role": "user", "content": "Explain bounded retries"}]

    teacher = await provider.generate("teacher", user_msg)
    assert teacher.provider == "mock"
    assert "postal mailroom" in teacher.text.lower()
    assert teacher.tokens_estimate >= 10

    auditor = await provider.generate("auditor", user_msg)
    assert "fact:" in auditor.text.lower()
    assert "assumption:" in auditor.text.lower()

    planner = await provider.generate("planner", user_msg)
    assert "step 1" in planner.text.lower()
    assert "estimate:" in planner.text.lower()

    agent_b = await provider.generate("agent_b", user_msg)
    assert "isolated session" in agent_b.text.lower()

    fallback = await provider.generate("custom_role", user_msg)
    assert "custom_role" in fallback.text


@pytest.mark.asyncio
async def test_mock_provider_scenarios():
    provider = DeterministicMockProvider()
    user_msg = [{"role": "user", "content": "Verify release compliance"}]

    unmit = await provider.generate("auditor", user_msg, scenario="failure_unmitigated")
    assert "zero-risk" in unmit.text.lower()

    mit = await provider.generate("auditor", user_msg, scenario="failure_mitigated")
    assert "unverified" in mit.text.lower()

    res_raw = await provider.generate("researcher", user_msg, scenario="researcher_handoff")
    parsed = HandoffPayload.model_validate(json.loads(res_raw.text))
    assert parsed.schema_version == "1.0"
    assert 0.0 <= parsed.confidence <= 1.0

    rev = await provider.generate("reviewer", user_msg, scenario="reviewer_handoff")
    assert "approved with notes" in rev.text.lower()


def test_provider_factory_returns_mock_by_default(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "mock")
    provider = get_provider()
    assert isinstance(provider, DeterministicMockProvider)
    assert provider.mode == "mock"

    # Without API key, openai mode safely falls back to mock
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "")
    assert isinstance(get_provider(), DeterministicMockProvider)


def test_seed_personas_is_idempotent(test_db):
    # Fixture already seeded once; seed again and modify one record
    seed_personas(test_db)
    personas = test_db.query(Persona).order_by(Persona.key).all()
    assert [p.key for p in personas] == ["auditor", "planner", "teacher"]

    teacher = test_db.query(Persona).filter(Persona.key == "teacher").first()
    teacher.display_name = "Custom Teacher"
    test_db.commit()

    seed_personas(test_db)
    personas_after = test_db.query(Persona).order_by(Persona.key).all()
    assert len(personas_after) == 3
    teacher_after = test_db.query(Persona).filter(Persona.key == "teacher").first()
    assert teacher_after.display_name == "Custom Teacher"
