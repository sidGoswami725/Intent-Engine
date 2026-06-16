"""
api/services/llm/ollama_provider.py

LLM provider that calls a locally-running Ollama server.

Supported models (set OLLAMA_MODEL in .env):
  - qwen3:8b          (recommended)
  - llama3.2
  - phi3
  - mistral
  - any model available via `ollama pull <model>`

Ollama docs: https://github.com/ollama/ollama
"""

import httpx

from api.services.llm.base_provider import BaseProvider
from api.utils.config import get_settings
from api.utils.logger import get_logger

log = get_logger(__name__)


class OllamaProvider(BaseProvider):
    """
    Calls the Ollama /api/generate endpoint (synchronous HTTP).

    The Ollama server must be running before this provider can be used.
    Start it with: `ollama serve`
    """

    def __init__(self) -> None:
        self._settings = get_settings()
        self._base_url = self._settings.ollama_base_url.rstrip("/")
        self._model = self._settings.ollama_model
        self._temperature = self._settings.llm_temperature
        self._max_tokens = self._settings.llm_max_tokens

        log.info(
            "ollama_provider_initialised",
            base_url=self._base_url,
            model=self._model,
        )

    @property
    def provider_name(self) -> str:
        return "ollama"

    @property
    def model_name(self) -> str:
        return self._model

    def extract_intent(self, context: str) -> str:
        """
        POST to /api/chat and return the model's response text.

        Args:
            context: Fully-rendered prompt string.

        Returns:
            Raw model output.

        Raises:
            RuntimeError: On HTTP errors or connectivity issues.
        """
        url = f"{self._base_url}/api/chat"
        payload = {
            "model": self._model,
            "messages": [{"role": "user", "content": context}],
            "stream": False,
            "options": {
                "temperature": self._temperature,
                "num_predict": self._max_tokens,
            },
        }

        log.debug("ollama_request", model=self._model, prompt_length=len(context))

        try:
            with httpx.Client(timeout=120.0) as client:
                response = client.post(url, json=payload)
                response.raise_for_status()
        except httpx.ConnectError as exc:
            raise RuntimeError(
                f"Cannot reach Ollama at {self._base_url}. "
                "Is `ollama serve` running? "
                f"Original error: {exc}"
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Ollama returned HTTP {exc.response.status_code}: "
                f"{exc.response.text}"
            ) from exc

        data = response.json()
        raw_output: str = data.get("message", {}).get("content", "")

        log.debug(
            "ollama_response",
            model=self._model,
            output_length=len(raw_output),
        )

        return raw_output
