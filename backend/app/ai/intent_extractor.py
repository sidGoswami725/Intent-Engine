"""app.ai.intent_extractor — extract a validated IntentSpec from raw user input.

Responsibility : call LLMGateway.complete_json with the intent-extraction prompt,
                 validate the returned dict into a Pydantic IntentSpec, and return it.

MUST NOT       : reference catalog products, SKUs, or scoring logic.
                 The model's sole job is to parse the user's need into structured
                 fields — it NEVER selects or names products (INV-02).
                 Does NOT import app.engine or app.catalog (INV-01).
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from app.ai.gateway import LLMGateway
from app.ai.prompts import INTENT_EXTRACTOR_SCHEMA, INTENT_EXTRACTOR_SYSTEM
from app.contracts import IntentSpec


class IntentExtractionError(ValueError):
    """Raised when the LLM response cannot be parsed into a valid IntentSpec."""


# ---------------------------------------------------------------------------
# Null-safety normaliser
# ---------------------------------------------------------------------------

def _normalise_model_output(raw: dict[str, Any]) -> dict[str, Any]:
    """Coerce null / missing values returned by the model to safe defaults.

    Models (including Bedrock Nova) sometimes return null for fields that
    Pydantic expects to be a dict or list.  This function converts those
    null values to their correct empty types BEFORE validation so that the
    IntentSpec schema is never weakened.

    Rules applied (all non-destructive — only null → default substitutions):
      - top-level attributes:  null → {}
      - top-level owned_items: null → []
      - constraints block:
          - constraints itself: null → {}
          - dietary:            null → []
          - compatibility_target stays null (Optional is valid)

    Any field that is already a non-null value is left untouched.
    """
    # Work on a shallow copy so the caller's dict is not mutated
    d = dict(raw)

    # Top-level collections
    if d.get("attributes") is None:
        d["attributes"] = {}
    if d.get("owned_items") is None:
        d["owned_items"] = []

    # Constraints sub-object
    constraints = d.get("constraints")
    if constraints is None:
        constraints = {}
        d["constraints"] = constraints
    elif not isinstance(constraints, dict):
        # Unexpected type — reset to empty; Pydantic will handle validation
        constraints = {}
        d["constraints"] = constraints

    if constraints.get("dietary") is None:
        constraints["dietary"] = []

    return d


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract(
    raw_input: str,
    source: str,
    gateway: LLMGateway,
    context: dict[str, Any] | None = None,
) -> IntentSpec:
    """Parse *raw_input* into a validated IntentSpec via *gateway*.

    Parameters
    ----------
    raw_input:
        The user's free-form need as a string (typed text, extracted page text,
        or a serialised ambient event).
    source:
        One of "typed", "page", "ambient" — forwarded to IntentSpec.source.
    gateway:
        Any LLMGateway implementation.  Use FakeGateway in tests.
    context:
        Optional extra context passed as additional user-message content
        (e.g. page title, event metadata).  Never contains catalog data.

    Returns
    -------
    IntentSpec
        Fully validated Pydantic model.

    Raises
    ------
    IntentExtractionError
        If the LLM returns a dict that fails IntentSpec validation, or if any
        other error occurs during extraction.
    """
    # Build the user message — raw input + optional extra context.
    # Context is caller-supplied metadata (page title, event type, etc.) —
    # never catalog items, SKUs, or scoring output.
    user_parts = [f'User need: "{raw_input}"']
    if context:
        # Serialise context as a simple key: value block — safe, no product data
        ctx_lines = "\n".join(f"{k}: {v}" for k, v in context.items())
        user_parts.append(f"Additional context:\n{ctx_lines}")
    user_parts.append(f'Source type: "{source}"')
    user_message = "\n\n".join(user_parts)

    try:
        raw_dict: dict[str, Any] = gateway.complete_json(
            system=INTENT_EXTRACTOR_SYSTEM,
            user=user_message,
            schema=INTENT_EXTRACTOR_SCHEMA,
        )
    except Exception as exc:
        raise IntentExtractionError(
            f"LLM call failed during intent extraction: {exc}"
        ) from exc

    # Ensure source is always set (model might omit or override it)
    raw_dict.setdefault("source", source)
    if raw_dict.get("source") != source:
        raw_dict["source"] = source  # caller-supplied source is authoritative

    # raw_input must match what was passed in
    raw_dict["raw_input"] = raw_input

    # Coerce null values to their correct empty types before Pydantic validation.
    # Bedrock Nova (and other models) may return null for optional collections.
    raw_dict = _normalise_model_output(raw_dict)

    try:
        return IntentSpec.model_validate(raw_dict)
    except ValidationError as exc:
        raise IntentExtractionError(
            f"LLM returned a dict that does not match IntentSpec schema.\n"
            f"Dict received: {raw_dict}\n"
            f"Validation errors: {exc}"
        ) from exc
