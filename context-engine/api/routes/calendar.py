"""
api/routes/calendar.py

POST /extract/calendar         — extract shopping intent from a calendar event.
GET  /extract/calendar/upcoming — predictive: fetch upcoming Google Calendar
                                  events and extract intent for each.

Rules:
  - This file contains ONLY HTTP endpoint definitions.
  - No business logic. No LLM calls. No validation logic.
  - Delegates entirely to context_service / calendar_service.
"""

from typing import List

from fastapi import APIRouter, HTTPException, Query, status

from api.schemas.request import CalendarContextRequest
from api.schemas.response import IntentResponse
from api.services.calendar_service import fetch_upcoming_events
from api.services.context_service import ContextExtractionError, extract_from_calendar
from api.utils.logger import get_logger

log = get_logger(__name__)

router = APIRouter()


@router.post(
    "/calendar",
    response_model=IntentResponse,
    status_code=status.HTTP_200_OK,
    summary="Extract intent from a calendar event",
    description=(
        "Accepts a calendar event title and description, runs LLM-based intent extraction, "
        "and returns a structured IntentResponse."
    ),
)
def extract_calendar_intent(request: CalendarContextRequest) -> IntentResponse:
    """Extract shopping intent from a calendar event."""
    log.info(
        "calendar_extract_request",
        event_title=request.event_title,
        has_description=request.event_description is not None,
    )

    try:
        result = extract_from_calendar(request)
    except ContextExtractionError as exc:
        log.error(
            "calendar_extract_failed",
            event_title=request.event_title,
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


@router.get(
    "/calendar/upcoming",
    summary="Predictive: fetch upcoming events and extract intent",
    description=(
        "Fetches upcoming events from the user's Google Calendar, "
        "runs LLM-based intent extraction on each, and returns "
        "events paired with their predicted shopping intents."
    ),
)
def upcoming_calendar_intents(
    days: int = Query(default=7, ge=1, le=30, description="Days ahead to look"),
    max_events: int = Query(default=10, ge=1, le=20, description="Max events to fetch"),
) -> List[dict]:
    """
    Predictive calendar integration.

    Flow:
      1. Fetch upcoming events from Google Calendar API
      2. For each event, run LLM intent extraction
      3. Return events with their predicted intents
    """
    events = fetch_upcoming_events(days_ahead=days, max_results=max_events)

    if not events:
        return []

    results = []
    for event in events:
        prediction = None
        error = None

        desc_parts = []
        if event.get("event_description"):
            desc_parts.append(event["event_description"])
        if event.get("attendees_count"):
            desc_parts.append(f"{event['attendees_count']} attendees")

        try:
            request = CalendarContextRequest(
                event_title=event["event_title"],
                event_description=" | ".join(desc_parts) if desc_parts else None,
            )
            prediction = extract_from_calendar(request)
        except ContextExtractionError as exc:
            error = str(exc)
            log.warning(
                "calendar_prediction_failed",
                event_title=event["event_title"],
                error=error,
            )
        except Exception as exc:
            error = str(exc)

        results.append({
            "event": event,
            "prediction": prediction,
            "error": error,
        })

    log.info(
        "calendar_upcoming_processed",
        total_events=len(events),
        successful=sum(1 for r in results if r["prediction"]),
    )

    return results
