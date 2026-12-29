import os
import secrets

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_database_url() -> str:
    if os.environ.get("VERCEL"):
        return "sqlite:////tmp/rolelab.db"
    return "sqlite:///./rolelab.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = Field(default_factory=_default_database_url)
    llm_provider: str = "mock"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    max_steps_per_run: int = 10
    per_call_timeout_seconds: float = 5.0
    run_deadline_seconds: float = 30.0
    max_retries: int = 2
    max_input_chars: int = 4000
    max_token_budget: int = 2500
    max_output_chars: int = 8000
    # Trace settings
    trace_store_raw_prompts: bool = False

    # Authentication & RBAC — loaded from AUTH_SECRET_KEY env var; ephemeral random fallback if unset
    auth_secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(32))
    auth_token_ttl_minutes: int = 480
    seed_demo_users: bool = True


settings = Settings()
