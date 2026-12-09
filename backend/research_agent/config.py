"""Settings, loaded from environment variables or the repo-root .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # Fake mode: no API calls at all. Planner, researcher and writer return canned
    # output so the lifecycle, API and UI can be exercised without keys.
    fake_mode: bool = False

    # OpenRouter (all model calls go through it)
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    # Model per role. Check current IDs at https://openrouter.ai/models
    model_planner: str = "anthropic/claude-sonnet-4.5"
    model_supervisor: str = "anthropic/claude-sonnet-4.5"
    model_worker: str = "deepseek/deepseek-chat"
    model_writer: str = "anthropic/claude-sonnet-4.5"

    # Web search
    tavily_api_key: str = ""

    # Postgres (pgvector image from docker-compose). Empty -> in-memory store.
    database_url: str = ""

    # Langfuse Cloud (tracing is enabled only when both keys are set)
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = "https://cloud.langfuse.com"

    # Research limits
    max_findings_chars: int = 60_000
    researcher_recursion_limit: int = 150

    # API
    cors_origins: str = "http://localhost:3000"

    @property
    def tracing_enabled(self) -> bool:
        return bool(self.langfuse_public_key and self.langfuse_secret_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
