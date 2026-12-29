from app.config import settings
from app.providers.base import ModelProvider
from app.providers.mock import DeterministicMockProvider
from app.providers.openai_provider import OpenAIProvider


def get_provider() -> ModelProvider:
    if settings.llm_provider.lower() == "openai" and settings.openai_api_key.strip():
        return OpenAIProvider(
            api_key=settings.openai_api_key,
            model=settings.openai_model,
            timeout_seconds=settings.per_call_timeout_seconds,
        )
    return DeterministicMockProvider()
