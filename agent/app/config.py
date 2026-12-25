"""Settings read from environment variables (or agent/.env), checked by Pydantic at startup."""
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# agent/.env, found from this file's location, so it works whatever folder you start from (MCP clients start elsewhere).
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    # SecretStr hides the value in logs and error messages: printing it shows "**********".
    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-120b"
    groq_timeout_seconds: float = 20

    # The same database as the Node.js backend (local Docker by default).
    database_url: str = "postgresql://postgres:postgres@localhost:5432/retailpulse"
    # Policy search: same values as the Node.js app's RAG_TOP_K and RAG_MIN_SIMILARITY.
    rag_top_k: int = 4
    rag_min_similarity: float = 0.45

    # Managers send this in the X-Manager-Key header to approve or reject reorders.
    manager_api_key: SecretStr | None = None

    # Where conversations are saved: "memory" (lost on restart) or "postgres" (the "agent" schema of database_url).
    checkpoint_store: Literal["memory", "postgres"] = "memory"


@lru_cache  # read the environment once, then reuse the same object
def get_settings() -> Settings:
    return Settings()
