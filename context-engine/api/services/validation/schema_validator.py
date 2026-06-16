"""
api/services/validation/schema_validator.py

Validates a parsed dict against the IntentResponse schema.

Responsibilities:
  - Ensure all required keys are present
  - Coerce values to their enum types
  - Apply confidence floor (min threshold → override intent to "unknown")
  - Return a fully validated IntentResponse instance
"""

from typing import Any, Dict

from pydantic import ValidationError

from api.schemas.enums import ContextSource
from api.schemas.response import IntentResponse
from api.utils.constants import MIN_CONFIDENCE_THRESHOLD, REQUIRED_RESPONSE_KEYS
from api.utils.logger import get_logger

log = get_logger(__name__)


class SchemaValidationError(Exception):
    """Raised when the parsed dict cannot be coerced into IntentResponse."""


def _coerce_enum_fields(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalise raw string values to their enum equivalents.

    - Lowercases intent, source, event_type
    - Falls back to 'unknown' intent if value is not in ShoppingIntent
    - Falls back to None event_type if value is not in EventType
    """
    result = dict(data)

    # source
    source_val = str(result.get("source", "browser")).lower().strip()
    try:
        result["source"] = ContextSource(source_val)
    except ValueError:
        log.warning("unknown_source_coerced", original=source_val)
        result["source"] = ContextSource.BROWSER

    # intent — free-form string, just normalize
    intent_val = str(result.get("intent", "unknown")).lower().strip()
    result["intent"] = intent_val if intent_val else "unknown"

    # event_type — free-form string, just normalize
    event_val = result.get("event_type")
    if event_val and isinstance(event_val, str):
        result["event_type"] = event_val.lower().strip()
    else:
        result["event_type"] = None

    # entities — ensure it is a list of strings
    entities = result.get("entities", [])
    if not isinstance(entities, list):
        entities = []
    result["entities"] = [str(e).strip() for e in entities if str(e).strip()]

    # people_count — ensure int or None
    pc = result.get("people_count")
    if pc is not None:
        try:
            result["people_count"] = int(pc)
        except (TypeError, ValueError):
            result["people_count"] = None

    # confidence — ensure float in [0, 1]
    try:
        result["confidence"] = float(result.get("confidence", 0.0))
    except (TypeError, ValueError):
        result["confidence"] = 0.0

    result["confidence"] = max(0.0, min(1.0, result["confidence"]))

    return result


def validate_intent_response(data: Dict[str, Any]) -> IntentResponse:
    """
    Coerce and validate a parsed dict into an IntentResponse.

    Steps:
      1. Check required keys presence
      2. Coerce enum fields
      3. Apply confidence floor (low confidence → intent = "unknown")
      4. Run Pydantic model validation

    Args:
        data: Parsed Python dict from the JSON validator.

    Returns:
        Fully validated IntentResponse instance.

    Raises:
        SchemaValidationError: If required keys are missing or Pydantic rejects the data.
    """
    # 1. Required-key presence check
    missing = REQUIRED_RESPONSE_KEYS - set(data.keys())
    if missing:
        raise SchemaValidationError(
            f"Model response is missing required fields: {missing}. "
            f"Got keys: {set(data.keys())}"
        )

    # 2. Coerce
    coerced = _coerce_enum_fields(data)

    # 3. Confidence floor
    if coerced["confidence"] < MIN_CONFIDENCE_THRESHOLD:
        log.warning(
            "low_confidence_override",
            original_intent=coerced["intent"],
            confidence=coerced["confidence"],
            threshold=MIN_CONFIDENCE_THRESHOLD,
        )
        coerced["intent"] = "unknown"

    # 4. Pydantic validation
    try:
        return IntentResponse(**coerced)
    except ValidationError as exc:
        raise SchemaValidationError(
            f"Pydantic validation failed: {exc.errors()}"
        ) from exc
