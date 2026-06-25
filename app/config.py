"""Application configuration loaded from environment variables via Pydantic BaseSettings."""

from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """All runtime configuration read from .env or environment variables."""

    groq_api_key: str
    groq_model: str = "llama-3.3-70b-versatile"
    max_search_results: int = 5
    max_agent_retries: int = 2
    trace_dir: str = "./traces"
    report_dir: str = "./reports"
    log_level: str = "INFO"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


@lru_cache()
def get_settings() -> Settings:
    """Return the cached application settings singleton."""
    return Settings()
