"""
api/services/context_service.py

The central orchestrator of the Context Engine pipeline.

Pipeline:
  Raw Request
    → Extractor        (builds model-ready prompt)
    → LLM Provider     (runs inference)
    → JSON Validator   (parses and cleans raw output)
    → Schema Validator (coerces + validates → IntentResponse)
    → (retry loop if parsing fails)

This is the ONLY module that routes call for extraction.
Routes must never import extractors, providers, or validators directly.
"""

from typing import Callable, Union

from api.schemas.request import BrowserContextRequest, CalendarContextRequest, LinkContextRequest
from api.schemas.response import IntentResponse
from api.services.extraction.browser_extractor import build_browser_prompt
from api.services.extraction.calendar_extractor import build_calendar_prompt
from api.services.extraction.link_extractor import build_link_prompt, scrape_url
from api.services.intent_store import push as store_intent
from api.services.llm.provider_factory import get_provider
from api.services.validation.json_validator import JSONParseError, parse_model_output
from api.services.validation.schema_validator import (
    SchemaValidationError,
    validate_intent_response,
)
from api.utils.config import get_settings
from api.utils.logger import get_logger

log = get_logger(__name__)


class ContextExtractionError(Exception):
    """
    Raised when the full extraction pipeline fails after all retries.

    Attributes:
        message:  Human-readable description of the failure.
        attempts: Number of LLM calls that were made before giving up.
    """

    def __init__(self, message: str, attempts: int) -> None:
        super().__init__(message)
        self.attempts = attempts


def _run_pipeline(prompt: str, source_label: str, *, store: bool = True) -> IntentResponse:
    """
    Execute the full extraction pipeline with retry logic.

    Args:
        prompt:       Fully-rendered prompt string from an extractor.
        source_label: Human-readable label for logging (e.g., "browser").
        store:        Whether to push the result into the intent store for polling.

    Returns:
        Validated IntentResponse.

    Raises:
        ContextExtractionError: After exhausting all retries.
    """
    settings = get_settings()
    provider = get_provider()
    max_retries = settings.llm_max_retries
    last_error: Exception | None = None

    for attempt in range(1, max_retries + 1):
        log.info(
            "extraction_attempt",
            source=source_label,
            attempt=attempt,
            max_retries=max_retries,
            provider=provider.provider_name,
            model=provider.model_name,
        )

        try:
            raw_output = provider.extract_intent(prompt)
            parsed = parse_model_output(raw_output)
            result = validate_intent_response(parsed)

            if store:
                store_intent(result)
            log.info(
                "extraction_success",
                source=source_label,
                intent=result.intent,
                confidence=result.confidence,
                attempt=attempt,
            )
            return result

        except JSONParseError as exc:
            last_error = exc
            log.warning(
                "json_parse_retry",
                source=source_label,
                attempt=attempt,
                error=str(exc),
            )
        except SchemaValidationError as exc:
            last_error = exc
            log.warning(
                "schema_validation_retry",
                source=source_label,
                attempt=attempt,
                error=str(exc),
            )
        except RuntimeError as exc:
            # Provider-level error (e.g., Ollama unreachable) — do not retry
            log.error(
                "provider_error",
                source=source_label,
                attempt=attempt,
                error=str(exc),
            )
            raise ContextExtractionError(
                f"LLM provider error: {exc}", attempts=attempt
            ) from exc

    raise ContextExtractionError(
        f"Extraction failed after {max_retries} attempts. "
        f"Last error: {last_error}",
        attempts=max_retries,
    )


def extract_from_browser(request: BrowserContextRequest) -> IntentResponse:
    """
    Run the full pipeline for a browser context signal.

    Args:
        request: Validated browser request.

    Returns:
        IntentResponse with source="browser".
    """
    prompt = build_browser_prompt(request)
    return _run_pipeline(prompt, source_label="browser")


def extract_from_calendar(request: CalendarContextRequest) -> IntentResponse:
    """
    Run the full pipeline for a calendar context signal.

    Args:
        request: Validated calendar request.

    Returns:
        IntentResponse with source="calendar".
    """
    prompt = build_calendar_prompt(request)
    return _run_pipeline(prompt, source_label="calendar")


def extract_from_link(request: LinkContextRequest) -> tuple[IntentResponse, dict]:
    """
    Scrape a URL, run LLM extraction, and return the intent plus scrape metadata.

    Returns:
        (IntentResponse, metadata_dict) where metadata includes content_type and char count.

    Raises:
        ContextExtractionError: If scraping or extraction fails.
    """
    try:
        content, content_type = scrape_url(str(request.url))
    except ValueError as exc:
        raise ContextExtractionError(str(exc), attempts=0) from exc

    prompt = build_link_prompt(str(request.url), content, content_type)
    result = _run_pipeline(prompt, source_label="link", store=False)

    metadata = {
        "content_type": content_type,
        "chars_extracted": len(content),
        "url": str(request.url),
    }
    return result, metadata
