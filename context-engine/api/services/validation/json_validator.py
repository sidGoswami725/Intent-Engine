"""
api/services/validation/json_validator.py

Responsible for parsing raw model output into a clean Python dict.

The model is instructed to return pure JSON, but LLMs sometimes:
  - Wrap output in markdown fences (```json ... ```)
  - Include leading/trailing prose
  - Emit truncated or malformed JSON

This module handles all cleanup before the schema validator runs.
"""

import json
import re
from typing import Any, Dict

from api.utils.logger import get_logger

log = get_logger(__name__)


class JSONParseError(Exception):
    """Raised when all cleanup strategies fail to produce valid JSON."""


def _strip_markdown_fences(text: str) -> str:
    """
    Remove ```json ... ``` or ``` ... ``` wrappers if present.

    Example:
        Input:  ```json\n{"foo": "bar"}\n```
        Output: {"foo": "bar"}
    """
    # Match optional 'json' language tag
    pattern = r"```(?:json)?\s*\n?(.*?)\n?\s*```"
    match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return text


def _extract_first_json_object(text: str) -> str:
    """
    Extract the first {...} block from text, handling prose before/after.

    Example:
        Input:  "Sure! Here is the JSON: {"foo": "bar"} Hope that helps!"
        Output: {"foo": "bar"}
    """
    start = text.find("{")
    if start == -1:
        return text

    depth = 0
    for i, ch in enumerate(text[start:], start=start):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]

    # Unclosed brace — return from start to end and let json.loads fail clearly
    return text[start:]


def _clean_control_characters(text: str) -> str:
    """Remove ASCII control characters (except newline/tab) that break JSON parsing."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)


def parse_model_output(raw_output: str) -> Dict[str, Any]:
    """
    Apply a sequence of cleanup strategies and return a parsed dict.

    Strategy order:
      1. Direct parse (model output is clean JSON)
      2. Strip markdown fences
      3. Extract first JSON object from prose-wrapped output
      4. Strip control characters + re-extract

    Args:
        raw_output: The raw string returned by the LLM provider.

    Returns:
        Parsed JSON as a Python dict.

    Raises:
        JSONParseError: If none of the cleanup strategies produce valid JSON.
    """
    if not raw_output or not raw_output.strip():
        raise JSONParseError("Model returned an empty response.")

    candidates = [
        raw_output.strip(),
        _strip_markdown_fences(raw_output.strip()),
        _extract_first_json_object(raw_output.strip()),
        _extract_first_json_object(
            _clean_control_characters(_strip_markdown_fences(raw_output.strip()))
        ),
    ]

    last_error: Exception | None = None
    for i, candidate in enumerate(candidates):
        try:
            parsed = json.loads(candidate)
            if i > 0:
                log.debug(
                    "json_cleanup_strategy_used",
                    strategy_index=i,
                    candidate_preview=candidate[:120],
                )
            return parsed
        except json.JSONDecodeError as exc:
            last_error = exc
            continue

    log.warning(
        "json_parse_failed",
        raw_preview=raw_output[:200],
        error=str(last_error),
    )
    raise JSONParseError(
        f"All JSON cleanup strategies failed. Last error: {last_error}. "
        f"Raw output preview: {raw_output[:200]!r}"
    )
