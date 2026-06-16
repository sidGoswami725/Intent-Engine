"""
api/services/llm/provider_factory.py

Factory that resolves the LLM_PROVIDER setting to a concrete provider instance.

To add a new provider:
  1. Create api/services/llm/<name>_provider.py implementing BaseProvider
  2. Import it here and add an entry to _REGISTRY
  3. Set LLM_PROVIDER=<name> in .env — nothing else changes

The rest of the application always receives a BaseProvider instance
and never knows which concrete implementation is behind it.
"""

from functools import lru_cache
from typing import Dict, Type

from api.services.llm.base_provider import BaseProvider
from api.services.llm.bedrock_provider import BedrockProvider
from api.services.llm.ollama_provider import OllamaProvider
from api.services.llm.qwen_provider import QwenProvider
from api.utils.config import get_settings
from api.utils.logger import get_logger

log = get_logger(__name__)

# ── Provider Registry ──────────────────────────────────────────────────────────
# Map the LLM_PROVIDER env value → concrete provider class
_REGISTRY: Dict[str, Type[BaseProvider]] = {
    "ollama": OllamaProvider,
    "qwen": QwenProvider,
    "bedrock": BedrockProvider,
}


@lru_cache(maxsize=1)
def get_provider() -> BaseProvider:
    """
    Return the active LLM provider as a cached singleton.

    Reads LLM_PROVIDER from settings and instantiates the corresponding
    provider. Raises ValueError for unsupported provider names.

    Usage:
        provider = get_provider()
        raw = provider.extract_intent(prompt)
    """
    settings = get_settings()
    provider_key = settings.llm_provider.lower().strip()

    if provider_key not in _REGISTRY:
        supported = ", ".join(_REGISTRY.keys())
        raise ValueError(
            f"Unknown LLM provider '{provider_key}'. "
            f"Supported providers: {supported}. "
            "Check the LLM_PROVIDER value in your .env file."
        )

    provider_class = _REGISTRY[provider_key]
    provider = provider_class()

    log.info(
        "provider_resolved",
        provider=provider.provider_name,
        model=provider.model_name,
    )

    return provider
