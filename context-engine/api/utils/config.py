"""
api/utils/config.py

Centralised, type-safe application configuration.

All environment variables are read exactly ONCE here.
No other module should call os.environ or python-dotenv directly.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
from functools import lru_cache


class Settings(BaseSettings):
    """
    Application settings derived from environment variables.

    Pydantic-settings automatically reads from:
      1. Environment variables
      2. .env file (via model_config)
    """

    # ── LLM Provider ───────────────────────────────────────────────────────────
    llm_provider: str = Field(
        default="ollama",
        description="Active LLM provider. Supported: ollama | qwen | bedrock",
    )

    # ── Ollama ─────────────────────────────────────────────────────────────────
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        description="Base URL for the Ollama server.",
    )
    ollama_model: str = Field(
        default="qwen3:8b",
        description="Ollama model tag to use for inference.",
    )

    # ── Qwen (local / HuggingFace) ─────────────────────────────────────────────
    qwen_model_name: str = Field(
        default="Qwen/Qwen3-8B-Instruct",
        description="HuggingFace model ID for the Qwen provider.",
    )
    qwen_device: str = Field(
        default="cpu",
        description="Inference device for local Qwen: cpu | cuda | mps",
    )

    # ── Inference Tuning ───────────────────────────────────────────────────────
    llm_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    llm_max_tokens: int = Field(default=512, ge=64)
    llm_max_retries: int = Field(
        default=3,
        ge=1,
        description="How many times to retry if the model returns malformed JSON.",
    )

    # ── App ────────────────────────────────────────────────────────────────────
    app_env: str = Field(default="development")
    log_level: str = Field(default="INFO")
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return a cached singleton Settings instance.

    Use ``get_settings()`` everywhere — never instantiate Settings directly
    in library code so that tests can override via monkeypatching the cache.
    """
    return Settings()
