"""
api/routes/link.py

POST /extract/link — Magic Link Resolver.

Accepts a URL, scrapes content (YouTube transcript or article text),
runs LLM intent extraction via Bedrock, and returns the result.
"""

from fastapi import APIRouter, HTTPException, status

from api.schemas.request import LinkContextRequest
from api.schemas.response import IntentResponse
from api.services.context_service import ContextExtractionError, extract_from_link
from api.utils.logger import get_logger

log = get_logger(__name__)

router = APIRouter()


@router.post(
    "/link",
    status_code=status.HTTP_200_OK,
    summary="Extract intent from a URL (Magic Link Resolver)",
    description=(
        "Accepts a URL (YouTube video, blog, article), scrapes the content, "
        "runs LLM-based intent extraction, and returns a structured response "
        "with the extracted intent plus scrape metadata."
    ),
)
def extract_link_intent(request: LinkContextRequest) -> dict:
    log.info("link_extract_request", url=str(request.url))

    try:
        result, metadata = extract_from_link(request)
    except ContextExtractionError as exc:
        log.error(
            "link_extract_failed",
            url=str(request.url),
            attempts=exc.attempts,
            error=str(exc),
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": "link_extraction_failed",
                "message": str(exc),
                "attempts": exc.attempts,
            },
        ) from exc

    return {
        "intent": result.model_dump(),
        "metadata": metadata,
    }
