"""
api/services/llm/bedrock_provider.py

LLM provider that calls AWS Bedrock via the boto3 Converse API.

This mirrors the Bedrock adapter used by the main backend
(app/ai/providers/bedrock.py), adapted to the context-engine's
BaseProvider contract.

Environment variables (read via Settings):
  BEDROCK_MODEL_ID   — model identifier (default: amazon.nova-lite-v1:0)
  AWS_REGION         — (or AWS_DEFAULT_REGION) boto3 session region
  AWS credentials    — picked up by boto3 from the standard chain
                       (env vars, ~/.aws/credentials, IAM role, etc.)

IMPORTANT: Install boto3 when using this provider:
  pip install boto3
"""

import json
import os

from api.services.llm.base_provider import BaseProvider
from api.utils.config import get_settings
from api.utils.logger import get_logger

log = get_logger(__name__)

_DEFAULT_MODEL = "amazon.nova-lite-v1:0"


class BedrockProvider(BaseProvider):
    """
    Calls AWS Bedrock's Converse API (synchronous boto3).

    AWS credentials must be configured via the standard boto3 chain
    (env vars, ~/.aws/credentials, or IAM role).
    """

    def __init__(self) -> None:
        self._settings = get_settings()
        self._model_id = os.getenv("BEDROCK_MODEL_ID", _DEFAULT_MODEL)
        self._region = (
            os.getenv("AWS_REGION")
            or os.getenv("AWS_DEFAULT_REGION", "us-east-1")
        )
        self._temperature = self._settings.llm_temperature
        self._max_tokens = self._settings.llm_max_tokens

        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError(
                "BedrockProvider requires 'boto3'. "
                "Install with: pip install boto3"
            ) from exc

        self._client = boto3.client(
            "bedrock-runtime",
            region_name=self._region,
        )

        log.info(
            "bedrock_provider_initialised",
            model=self._model_id,
            region=self._region,
        )

    @property
    def provider_name(self) -> str:
        return "bedrock"

    @property
    def model_name(self) -> str:
        return self._model_id

    def _split_prompt(self, context: str) -> tuple[str, str]:
        """
        Split the fully-rendered prompt into (system_prompt, user_prompt).

        The extractors concatenate them as:
            system_prompt + "\\n\\n" + user_prompt

        Strategy:
          1. Split on the first double-newline that separates the system block
             from the source-specific user block. The system prompt ends at the
             first blank line after the OUTPUT FORMAT line.
          2. If that fails, split on the first double-newline unconditionally.
          3. Last resort: treat the entire string as the user prompt with a
             minimal fallback system prompt.

        Note: We deliberately do NOT split on "You are extracting" because
        that phrase appears inside the user prompt for link/browser sources,
        causing the user content to be sent as the system message.
        """
        # The system_prompt.txt ends with the OUTPUT FORMAT line and a blank line.
        # Everything after the first double-newline break following "OUTPUT FORMAT"
        # is the user / context-specific portion.
        output_format_marker = "OUTPUT FORMAT"
        idx = context.find(output_format_marker)
        if idx > 0:
            # Find the next double-newline after the OUTPUT FORMAT block
            end_of_system = context.find("\n\n", idx)
            if end_of_system > 0:
                return context[:end_of_system].strip(), context[end_of_system:].strip()

        # Fallback: split on first double-newline
        sep = context.find("\n\n")
        if sep > 0:
            return context[:sep].strip(), context[sep:].strip()

        # Last resort — send everything as the user message
        return (
            "You are a JSON-only intent extraction engine. Return ONLY valid JSON.",
            context,
        )

    def extract_intent(self, context: str) -> str:
        """
        Send the prompt to Bedrock via the Converse API and return raw text.

        Properly splits the combined prompt into system and user roles
        so Bedrock receives the full JSON extraction instructions as the
        system prompt, and the event-specific context as the user message.

        Args:
            context: Fully-rendered prompt string (system + user concatenated).

        Returns:
            Raw model output string.

        Raises:
            RuntimeError: On boto3 / Bedrock errors.
        """
        system_prompt, user_prompt = self._split_prompt(context)

        log.debug(
            "bedrock_request",
            model=self._model_id,
            prompt_length=len(context),
            system_length=len(system_prompt),
            user_length=len(user_prompt),
        )

        try:
            response = self._client.converse(
                modelId=self._model_id,
                system=[{"text": system_prompt}],
                messages=[
                    {"role": "user", "content": [{"text": user_prompt}]},
                ],
                inferenceConfig={
                    "maxTokens": self._max_tokens,
                    "temperature": self._temperature,
                },
            )
        except Exception as exc:
            raise RuntimeError(
                f"Bedrock converse call failed for model '{self._model_id}': {exc}"
            ) from exc

        raw_output: str = response["output"]["message"]["content"][0]["text"]

        log.debug(
            "bedrock_response",
            model=self._model_id,
            output_length=len(raw_output),
            output_preview=raw_output[:200],
        )

        return raw_output
