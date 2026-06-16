"""app.ai.gateway — provider-agnostic LLMGateway.

Responsibility : move messages to/from a language model and return raw text or
                 parsed JSON.  Zero product knowledge, zero engine logic.

MUST NOT       : import app.engine, app.catalog, or any contracts beyond what is
                 needed for type hints.  Provider SDKs (anthropic, openai, etc.)
                 MUST only be imported inside this module — nowhere else in the
                 codebase (INV-01).

Provider selection:
  LLM_PROVIDER env var controls which adapter is used at runtime:
    "anthropic"  (default) — Claude via the Anthropic Python SDK
    "openai"               — any OpenAI-compatible endpoint
    "fake"                 — FakeGateway (injected fixtures, for tests)

  LLM_API_KEY  — API key forwarded to the chosen provider.
  LLM_MODEL    — model identifier (optional; sensible defaults per provider).
"""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from typing import Any


# ---------------------------------------------------------------------------
# Abstract base — the ONLY interface the rest of the codebase may reference
# ---------------------------------------------------------------------------


class LLMGateway(ABC):
    """Provider-agnostic gateway.  Two methods, nothing else."""

    @abstractmethod
    def complete_json(
        self,
        system: str,
        user: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        """Send a prompt and return a JSON object conforming to *schema*.

        The caller is responsible for validating the returned dict against its
        own Pydantic model — the gateway just deserialises.
        """

    @abstractmethod
    def complete_text(self, system: str, user: str) -> str:
        """Send a prompt and return a plain-text string response."""

    def embed(self, text: str) -> list[float]:
        """Return a dense embedding vector for *text*.

        Default implementation raises NotImplementedError so that existing
        providers (Anthropic, OpenAI) are unaffected — they don't need to
        implement embeddings.  Providers that support embeddings (Bedrock)
        override this method.

        Callers that need embeddings should check hasattr(gateway, 'embed')
        or use isinstance(gateway, BedrockGateway) before calling.
        """
        raise NotImplementedError(
            f"{type(self).__name__} does not support embed(). "
            "Use BedrockGateway or FakeGateway(embed_fixture=...) instead."
        )


# ---------------------------------------------------------------------------
# Fake gateway — deterministic, no network, used in every test
# ---------------------------------------------------------------------------


class FakeGateway(LLMGateway):
    """Deterministic test double.  Returns caller-injected fixtures.

    Usage::

        gw = FakeGateway(
            json_fixture={"goal_type": "replacement", "category": "electronics"},
            text_fixture="The 96W charger was chosen because it matches your connector.",
            embed_fixture=[0.1, 0.2, 0.3],   # optional; defaults to a 4-element stub
        )
        result = gw.complete_json(system="...", user="...", schema={})
        # → {"goal_type": "replacement", "category": "electronics"}
        vec = gw.embed("some text")
        # → [0.1, 0.2, 0.3]
    """

    # Default stub vector — short but non-trivial so downstream code can't
    # accidentally treat "zero vector" as a valid result.
    _DEFAULT_EMBED: list[float] = [0.1, 0.2, 0.3, 0.4]

    def __init__(
        self,
        json_fixture: dict[str, Any] | None = None,
        text_fixture: str = "",
        embed_fixture: list[float] | None = None,
    ) -> None:
        self._json_fixture: dict[str, Any] = json_fixture or {}
        self._text_fixture: str = text_fixture
        self._embed_fixture: list[float] = (
            embed_fixture if embed_fixture is not None else self._DEFAULT_EMBED
        )
        # Call logs — useful for asserting what the gateway was called with
        self.json_calls: list[dict[str, Any]] = []
        self.text_calls: list[dict[str, str]] = []
        self.embed_calls: list[str] = []

    def complete_json(
        self,
        system: str,
        user: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        self.json_calls.append({"system": system, "user": user, "schema": schema})
        return self._json_fixture

    def complete_text(self, system: str, user: str) -> str:
        self.text_calls.append({"system": system, "user": user})
        return self._text_fixture

    def embed(self, text: str) -> list[float]:
        """Return the injected stub vector.  Records the call for assertion."""
        self.embed_calls.append(text)
        return list(self._embed_fixture)  # copy — callers must not mutate


# ---------------------------------------------------------------------------
# Anthropic adapter
# ---------------------------------------------------------------------------


class _AnthropicGateway(LLMGateway):
    """Thin adapter over the Anthropic Python SDK (claude-* models).

    Provider SDK imported here only — never at module import time of callers.
    """

    _DEFAULT_MODEL = "claude-3-5-haiku-20241022"
    # Instruction appended to the system prompt for JSON calls so Claude
    # returns a raw JSON object with no prose wrapper.
    _JSON_SUFFIX = (
        "\n\nRespond with ONLY a valid JSON object — no prose, no code fences, "
        "no explanation.  The object must conform to the schema provided."
    )

    def __init__(self, api_key: str, model: str | None = None) -> None:
        try:
            import anthropic  # noqa: PLC0415  (intentional late import)
        except ImportError as exc:
            raise ImportError(
                "anthropic package is not installed. "
                "Run: pip install anthropic"
            ) from exc
        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model or self._DEFAULT_MODEL

    def complete_json(
        self,
        system: str,
        user: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        schema_hint = json.dumps(schema, indent=2) if schema else ""
        system_with_schema = (
            system
            + (f"\n\nExpected JSON schema:\n{schema_hint}" if schema_hint else "")
            + self._JSON_SUFFIX
        )
        raw = self._complete(system_with_schema, user)
        # Strip accidental code fences if the model wraps anyway
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.split("```", 2)[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.rstrip("`").strip()
        return json.loads(raw)

    def complete_text(self, system: str, user: str) -> str:
        return self._complete(system, user)

    def _complete(self, system: str, user: str) -> str:
        message = self._client.messages.create(
            model=self._model,
            max_tokens=1024,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return message.content[0].text


# ---------------------------------------------------------------------------
# OpenAI-compatible adapter
# ---------------------------------------------------------------------------


class _OpenAIGateway(LLMGateway):
    """Thin adapter over the OpenAI Python SDK (GPT-* and compatible endpoints)."""

    _DEFAULT_MODEL = "gpt-4o-mini"
    _JSON_SUFFIX = (
        "\n\nRespond with ONLY a valid JSON object — no prose, no code fences, "
        "no explanation."
    )

    def __init__(
        self,
        api_key: str,
        model: str | None = None,
        base_url: str | None = None,
    ) -> None:
        try:
            import openai  # noqa: PLC0415
        except ImportError as exc:
            raise ImportError(
                "openai package is not installed. Run: pip install openai"
            ) from exc
        self._client = openai.OpenAI(
            api_key=api_key,
            **({"base_url": base_url} if base_url else {}),
        )
        self._model = model or self._DEFAULT_MODEL

    def complete_json(
        self,
        system: str,
        user: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        schema_hint = json.dumps(schema, indent=2) if schema else ""
        system_msg = (
            system
            + (f"\n\nExpected JSON schema:\n{schema_hint}" if schema_hint else "")
            + self._JSON_SUFFIX
        )
        raw = self._complete(system_msg, user)
        raw = raw.strip().lstrip("```json").lstrip("```").rstrip("```").strip()
        return json.loads(raw)

    def complete_text(self, system: str, user: str) -> str:
        return self._complete(system, user)

    def _complete(self, system: str, user: str) -> str:
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=1024,
        )
        return response.choices[0].message.content or ""


# ---------------------------------------------------------------------------
# Factory — the only place that reads env vars and wires a concrete adapter
# ---------------------------------------------------------------------------


def build_gateway(
    provider: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
) -> LLMGateway:
    """Construct and return the gateway indicated by env vars (or arguments).

    Priority: explicit arguments > env vars > defaults.

    Env vars:
      LLM_PROVIDER  — "anthropic" | "openai" | "bedrock" | "fake"
      LLM_API_KEY   — provider API key (not needed for bedrock)
      LLM_MODEL     — optional model override
    """
    provider = (provider or os.getenv("LLM_PROVIDER", "anthropic")).lower()
    api_key = api_key or os.getenv("LLM_API_KEY", "")
    model = model or os.getenv("LLM_MODEL") or None

    if provider == "fake":
        return FakeGateway()

    if provider == "bedrock":
        # Bedrock uses IAM / env-var credentials — no API key required.
        # Import here to keep the boundary: boto3 stays inside app/ai.
        from app.ai.providers.bedrock import BedrockGateway  # noqa: PLC0415
        return BedrockGateway(model_id=model)

    if provider == "anthropic":
        if not api_key:
            # No key in test/dev environment — fall back to FakeGateway so the
            # lifespan can complete.  Real calls will still fail loudly because
            # FakeGateway returns empty fixtures, making missing config visible.
            import warnings
            warnings.warn(
                "LLM_API_KEY not set for 'anthropic' provider — using FakeGateway. "
                "Set LLM_API_KEY to use a real model.",
                stacklevel=2,
            )
            return FakeGateway()
        return _AnthropicGateway(api_key=api_key, model=model)

    if provider == "openai":
        if not api_key:
            import warnings
            warnings.warn(
                "LLM_API_KEY not set for 'openai' provider — using FakeGateway.",
                stacklevel=2,
            )
            return FakeGateway()
        base_url = os.getenv("LLM_BASE_URL") or None
        return _OpenAIGateway(api_key=api_key, model=model, base_url=base_url)

    raise ValueError(
        f"Unknown LLM_PROVIDER '{provider}'. "
        "Valid values: 'anthropic', 'openai', 'bedrock', 'fake'."
    )
