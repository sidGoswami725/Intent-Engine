"""
api/routes/extract.py

POST /extract/browser — extract shopping intent from a browser page title.

Rules:
  - This file contains ONLY HTTP endpoint definitions.
  - No business logic. No LLM calls. No validation logic.
  - Delegates entirely to context_service.
"""

from fastapi import APIRouter, HTTPException, status

from api.schemas.request import BrowserContextRequest
from api.schemas.response import IntentResponse
from api.services.context_service import ContextExtractionError, extract_from_browser
from api.utils.logger import get_logger

log = get_logger(__name__)

router = APIRouter()


@router.post(
    "/browser",
    response_model=IntentResponse,
    status_code=status.HTTP_200_OK,
    summary="Extract intent from a browser page",
    description=(
        "Accepts a browser tab title and URL, runs LLM-based intent extraction, "
        "and returns a structured IntentResponse."
    ),
)
def extract_browser_intent(request: BrowserContextRequest) -> IntentResponse:
    """
    Extract shopping intent from the active browser tab context.

    Example request:
        {
            "title": "How To Make Paneer Butter Masala",
            "url": "https://www.youtube.com/watch?v=abc123"
        }

    Example response:
        {
            "source": "browser",
            "intent": "recipe",
            "entities": ["paneer", "butter", "cream"],
            "event_type": null,
            "people_count": null,
            "confidence": 0.95
        }
    """
    log.info("browser_extract_request", title=request.title, url=request.url)

    try:
        result = extract_from_browser(request)
    except ContextExtractionError as exc:
        log.error(
            "browser_extract_failed",
            title=request.title,
            attempts=exc.attempts,
            error=str(exc),
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": "intent_extraction_failed",
                "message": str(exc),
                "attempts": exc.attempts,
            },
        ) from exc

    return result