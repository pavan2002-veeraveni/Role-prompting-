from typing import Protocol


class TransientProviderError(Exception):
    """Raised for retryable provider failures (rate limits, brief network errors)."""


class ProviderResult:
    def __init__(self, text: str, tokens_estimate: int, model: str, provider: str):
        self.text = text
        self.tokens_estimate = tokens_estimate
        self.model = model
        self.provider = provider


class ModelProvider(Protocol):
    mode: str

    async def generate(self, role: str, messages: list[dict], scenario: str | None = None) -> ProviderResult:
        ...
