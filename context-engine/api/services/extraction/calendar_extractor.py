"""
api/services/extraction/calendar_extractor.py

Converts a raw CalendarContextRequest into a model-ready prompt string.

Responsibility:
  - Receive raw calendar input (event_title + event_description)
  - Load and render the calendar prompt template
  - Return a fully assembled prompt string for the LLM

This layer does NOT call the LLM. It only prepares input.
"""

from api.schemas.request import CalendarContextRequest
from api.utils.constants import CALENDAR_PROMPT_FILE, PROMPTS_DIR, SYSTEM_PROMPT_FILE
from api.utils.logger import get_logger

log = get_logger(__name__)

# Load prompt templates at module import time (fail fast if missing)
_SYSTEM_PROMPT: str = (PROMPTS_DIR / SYSTEM_PROMPT_FILE).read_text(encoding="utf-8").strip()
_CALENDAR_PROMPT_TEMPLATE: str = (PROMPTS_DIR / CALENDAR_PROMPT_FILE).read_text(encoding="utf-8").strip()


def build_calendar_prompt(request: CalendarContextRequest) -> str:
    """
    Render the calendar prompt template with the request values.

    Args:
        request: Validated CalendarContextRequest from the API layer.

    Returns:
        Complete prompt string: system instructions + user context.
        The LLM provider receives this string directly.
    """
    description = request.event_description or "not provided"

    user_prompt = _CALENDAR_PROMPT_TEMPLATE.format(
        event_title=request.event_title,
        event_description=description,
    )

    full_prompt = f"{_SYSTEM_PROMPT}\n\n{user_prompt}"

    log.debug(
        "calendar_prompt_built",
        event_title=request.event_title,
        has_description=request.event_description is not None,
        prompt_length=len(full_prompt),
    )

    return full_prompt
