"""app.ai.providers.bedrock — AWS Bedrock adapter implementing LLMGateway + embed().

Responsibility : wrap boto3 Bedrock Runtime calls behind the LLMGateway interface.
                 Adds embed() for Titan embeddings (used by semantic retrieval).

MUST NOT       : import app.engine, app.catalog, or any contracts beyond type hints.
                 boto3 is imported inside __init__ to keep the import boundary clean.

Environment variables:
  BEDROCK_MODEL_ID           — Nova / Lite model id
                               default: "amazon.nova-lite-v1:0"
  BEDROCK_EMBEDDING_MODEL_ID — Titan embedding model id
                               default: "amazon.titan-embed-text-v2:0"
  AWS_REGION                 — (or AWS_DEFAULT_REGION) boto3 session region
                               default: "us-east-1"
  AWS credentials            — picked up by boto3 from the standard chain
                               (env vars, ~/.aws/credentials, IAM role, etc.)
"""

from __future__ import annotations

import json
import os
from typing import Any

from app.ai.gateway import LLMGateway


_DEFAULT_TEXT_MODEL      = "amazon.nova-lite-v1:0"
_DEFAULT_EMBEDDING_MODEL = "amazon.titan-embed-text-v2:0"

_JSON_SUFFIX = (
    "\n\nRespond with ONLY a valid JSON object — no prose, no code fences, "
    "no explanation.  The object must conform to the schema provided."
)


class BedrockGateway(LLMGateway):
    """AWS Bedrock adapter.

    Implements the full LLMGateway interface (complete_text, complete_json)
    plus the embed() extension used by the semantic retrieval layer.
    Existing code that only uses complete_text / complete_json is unaffected.
    """

    def __init__(
        self,
        model_id: str | None = None,
        embedding_model_id: str | None = None,
        region: str | None = None,
    ) -> None:
        try:
            import boto3  # noqa: PLC0415 — intentional late import
        except ImportError as exc:
            raise ImportError(
                "boto3 is not installed.  Run: pip install boto3"
            ) from exc

        self._model_id = (
            model_id
            or os.getenv("BEDROCK_MODEL_ID", _DEFAULT_TEXT_MODEL)
        )
        self._embedding_model_id = (
            embedding_model_id
            or os.getenv("BEDROCK_EMBEDDING_MODEL_ID", _DEFAULT_EMBEDDING_MODEL)
        )
        _region = (
            region
            or os.getenv("AWS_REGION")
            or os.getenv("AWS_DEFAULT_REGION", "us-east-1")
        )

        # One shared runtime client for both text and embedding calls
        self._client = boto3.client(
            "bedrock-runtime",
            region_name=_region,
        )

    # ------------------------------------------------------------------
    # LLMGateway interface (required)
    # ------------------------------------------------------------------

    def complete_text(self, system: str, user: str) -> str:
        """Call the Nova model and return the assistant's text response."""
        body = self._build_converse_body(system, user)
        response = self._client.converse(
            modelId=self._model_id,
            **body,
        )
        return response["output"]["message"]["content"][0]["text"]

    def complete_json(
        self,
        system: str,
        user: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        """Call the Nova model and return a parsed JSON dict.

        Appends a JSON-only instruction to the system prompt so the model
        returns a raw object with no markdown wrapping.
        """
        schema_hint = json.dumps(schema, indent=2) if schema else ""
        augmented_system = (
            system
            + (f"\n\nExpected JSON schema:\n{schema_hint}" if schema_hint else "")
            + _JSON_SUFFIX
        )
        body = self._build_converse_body(augmented_system, user)
        response = self._client.converse(
            modelId=self._model_id,
            **body,
        )
        raw: str = response["output"]["message"]["content"][0]["text"].strip()

        # Strip accidental code fences (model occasionally wraps despite instruction)
        if raw.startswith("```"):
            raw = raw.split("```", 2)[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.rstrip("`").strip()

        return json.loads(raw)

    # ------------------------------------------------------------------
    # Embedding extension (used by semantic retrieval, not LLMGateway base)
    # ------------------------------------------------------------------

    def embed(self, text: str) -> list[float]:
        """Return a dense embedding vector for *text* using Amazon Titan.

        The returned list length depends on the embedding model:
          - titan-embed-text-v2:0 → 1024 floats (default)
          - titan-embed-text-v1   → 1536 floats

        This method is intentionally NOT on the LLMGateway ABC so that
        callers that only need text/JSON completion are unaffected.  The
        semantic retrieval layer will type-check for this method via
        hasattr() or a dedicated EmbeddingGateway protocol (future work).
        """
        payload = json.dumps({"inputText": text})
        response = self._client.invoke_model(
            modelId=self._embedding_model_id,
            contentType="application/json",
            accept="application/json",
            body=payload,
        )
        body = json.loads(response["body"].read())
        return body["embedding"]  # list[float]

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_converse_body(system: str, user: str) -> dict[str, Any]:
        """Build the converse() kwargs dict for a single-turn exchange."""
        return {
            "system": [{"text": system}],
            "messages": [
                {"role": "user", "content": [{"text": user}]},
            ],
            "inferenceConfig": {
                "maxTokens": 1024,
                "temperature": 0.0,   # deterministic output
            },
        }
