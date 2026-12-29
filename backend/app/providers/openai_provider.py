"""Live OpenAI Chat Completions provider using httpx (keys read strictly from env)."""

import httpx

from app.providers.base import ProviderResult, TransientProviderError

OPENAI_CHAT_COMPLETIONS_URL = "https://api.openai.com/v1/chat/completions"


class OpenAIProvider:
    mode = "openai"

    def __init__(self, api_key: str, model: str = "gpt-4o-mini", timeout_seconds: float = 10.0):
        if not api_key or not api_key.strip():
            raise ValueError("OPENAI_API_KEY must be set via environment variable to use OpenAIProvider.")
        self._api_key = api_key.strip()
        self.model = model
        self._timeout_seconds = timeout_seconds

    async def generate(self, role: str, messages: list[dict], scenario: str | None = None) -> ProviderResult:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "temperature": 0.2,
            "messages": messages,
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                response = await client.post(OPENAI_CHAT_COMPLETIONS_URL, headers=headers, json=payload)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise TransientProviderError(f"OpenAI network error: {type(exc).__name__}") from exc

        if response.status_code in (429, 500, 502, 503, 504):
            raise TransientProviderError(f"OpenAI transient HTTP {response.status_code}")
        if response.status_code >= 400:
            raise RuntimeError(f"OpenAI API error HTTP {response.status_code}")

        try:
            data = response.json()
            text = data["choices"][0]["message"]["content"]
            usage = data.get("usage") or {}
            tokens = int(usage.get("total_tokens") or max(len(text.split()) * 2, 1))
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise RuntimeError("Malformed response from OpenAI API.") from exc

        if not isinstance(text, str):
            raise RuntimeError("OpenAI response content is not text.")

        return ProviderResult(
            text=text,
            tokens_estimate=tokens,
            model=str(data.get("model") or self.model),
            provider=self.mode,
        )
