from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.config import settings
from app.providers.base import TransientProviderError
from app.providers.factory import get_provider
from app.providers.mock import DeterministicMockProvider
from app.providers.openai_provider import OpenAIProvider


def test_openai_provider_requires_api_key():
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        OpenAIProvider(api_key="   ")


def test_factory_selects_openai_when_configured(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "env-test-placeholder-key")
    monkeypatch.setattr(settings, "openai_model", "gpt-4o-mini")
    provider = get_provider()
    assert isinstance(provider, OpenAIProvider)
    assert provider.mode == "openai"

    monkeypatch.setattr(settings, "llm_provider", "mock")
    assert isinstance(get_provider(), DeterministicMockProvider)


@pytest.mark.asyncio
async def test_openai_provider_parses_chat_completion():
    fake_response = httpx.Response(
        200,
        json={
            "model": "gpt-4o-mini",
            "choices": [{"message": {"content": "Verified live response."}}],
            "usage": {"total_tokens": 42},
        },
        request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"),
    )
    mock_post = AsyncMock(return_value=fake_response)
    with patch.object(httpx.AsyncClient, "post", mock_post):
        provider = OpenAIProvider(api_key="env-test-key", model="gpt-4o-mini", timeout_seconds=5.0)
        result = await provider.generate("teacher", [{"role": "user", "content": "Hi"}])

    assert result.text == "Verified live response."
    assert result.tokens_estimate == 42
    assert result.provider == "openai"
    assert result.model == "gpt-4o-mini"


@pytest.mark.asyncio
@pytest.mark.parametrize("status_code", [429, 500, 502, 503, 504])
async def test_openai_provider_maps_transient_http_errors(status_code):
    fake_response = httpx.Response(
        status_code,
        json={"error": "temporary"},
        request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"),
    )
    with patch.object(httpx.AsyncClient, "post", AsyncMock(return_value=fake_response)):
        provider = OpenAIProvider(api_key="env-test-key")
        with pytest.raises(TransientProviderError):
            await provider.generate("auditor", [{"role": "user", "content": "Hi"}])


@pytest.mark.asyncio
async def test_openai_provider_maps_timeout_and_non_retryable_errors():
    with patch.object(httpx.AsyncClient, "post", AsyncMock(side_effect=httpx.ReadTimeout("timed out"))):
        provider = OpenAIProvider(api_key="env-test-key")
        with pytest.raises(TransientProviderError, match="ReadTimeout"):
            await provider.generate("auditor", [{"role": "user", "content": "Hi"}])

    bad_auth = httpx.Response(
        401,
        json={"error": "bad key"},
        request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"),
    )
    with patch.object(httpx.AsyncClient, "post", AsyncMock(return_value=bad_auth)):
        provider = OpenAIProvider(api_key="env-test-key")
        with pytest.raises(RuntimeError, match="HTTP 401"):
            await provider.generate("auditor", [{"role": "user", "content": "Hi"}])

    malformed = httpx.Response(
        200,
        json={"unexpected": True},
        request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"),
    )
    with patch.object(httpx.AsyncClient, "post", AsyncMock(return_value=malformed)):
        provider = OpenAIProvider(api_key="env-test-key")
        with pytest.raises(RuntimeError, match="Malformed"):
            await provider.generate("auditor", [{"role": "user", "content": "Hi"}])
