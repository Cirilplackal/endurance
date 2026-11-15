"""Application settings, read from environment variables and an optional .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the backend."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://endurance:change-me@localhost:5432/endurance"
    # Folder holding satellite_profiles/ and synthetic_incidents/; defaults to the repo's data/.
    data_dir: Path = Path(__file__).resolve().parents[3] / "data"
    ollama_base_url: str = "http://localhost:11434"
    # Key into app.llm.factory.PROVIDERS; swaps the LLM backend without code changes.
    llm_provider: str = "ollama"
    llm_model: str = "qwen3:4b"
    # Seconds to wait for one LLM reply.
    llm_timeout_s: float = 120.0
    mcp_satellite_ops_url: str = "http://localhost:8100/mcp"
    # Simulated minutes per real second.
    sim_speed: float = 1.0
    firms_map_key: str = ""
    # Browser origin allowed to call the API (the Next.js dev server).
    frontend_origin: str = "http://localhost:3000"
    log_level: str = "INFO"
    # Seconds to wait for a dependency before /health reports it as down.
    health_timeout_s: float = 2.0


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings instance."""
    return Settings()
