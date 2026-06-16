"""
api/services/extraction/browser_extractor.py

Converts a raw BrowserContextRequest into a model-ready prompt string.

Responsibility:
  - Receive raw browser input (title + url)
  - Load and render the browser prompt template
  - Return a fully assembled prompt string for the LLM

This layer does NOT call the LLM. It only prepares input.
"""

from pathlib import Path

from api.schemas.request import BrowserContextRequest
from api.utils.constants import BROWSER_PROMPT_FILE, PROMPTS_DIR, SYSTEM_PROMPT_FILE
from api.utils.logger import get_logger

log = get_logger(__name__)

# Load prompt templates at module import time (fail fast if missing)
_SYSTEM_PROMPT: str = (PROMPTS_DIR / SYSTEM_PROMPT_FILE).read_text(encoding="utf-8").strip()
_BROWSER_PROMPT_TEMPLATE: str = (PROMPTS_DIR / BROWSER_PROMPT_FILE).read_text(encoding="utf-8").strip()


def build_browser_prompt(request: BrowserContextRequest) -> str:
    """
    Render the browser prompt template with the request values.

    Args:
        request: Validated BrowserContextRequest from the API layer.

    Returns:
        Complete prompt string: system instructions + user context.
        The LLM provider receives this string directly.
    """
    url_str = request.url or "not provided"
    page_text_str = request.page_text or "not provided"

    user_prompt = _BROWSER_PROMPT_TEMPLATE.format(
        title=request.title,
        url=url_str,
        page_text=page_text_str,
    )

    full_prompt = f"{_SYSTEM_PROMPT}\n\n{user_prompt}"

    log.debug(
        "browser_prompt_built",
        title=request.title,
        url=url_str,
        has_page_text=request.page_text is not None,
        prompt_length=len(full_prompt),
    )

    return full_prompt
