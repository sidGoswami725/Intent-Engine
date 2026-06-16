"""app.adapters.ambient — Ambient Commerce: mocked event signal → IntentSpec.

Responsibility : map a structured event dict to an IntentSpec via a small
                 rule table.  The signal is always mocked (no real calendar,
                 weather, or user-history integration).  The resulting IntentSpec
                 MUST carry signal_mocked=True (INV-09).

MUST NOT       : call real calendar/weather APIs, import app.engine or app.catalog,
                 or return anything other than a valid IntentSpec (INV-03, INV-09).

Supported event_type values and their mappings:
  "flight"           → goal_type="kit",  category="travel",  template_id="kit_travel"
  "rain_forecast"    → goal_type="kit",  category="grocery", template_id="rain_essentials"
  "calendar_event"   → goal_type="kit",  category="grocery", template_id="snacks_kit"

Event format (matches master-plan Section 7):
  {
    "event_type": "flight" | "rain_forecast" | "calendar_event",
    "timestamp":  "<ISO-8601>",
    "payload":    { ... event-specific fields ... }
  }
"""

from __future__ import annotations

from typing import Any

from app.contracts import IntentSpec
from app.contracts.models import Constraints


# ---------------------------------------------------------------------------
# Rule table: event_type → (goal_type, category, template_id, urgency)
# ---------------------------------------------------------------------------

_EVENT_RULES: dict[str, dict[str, str]] = {
    "flight": {
        "goal_type":   "kit",
        "category":    "travel",
        "template_id": "kit_travel",
        "urgency":     "high",
    },
    "rain_forecast": {
        "goal_type":   "kit",
        "category":    "grocery",
        "template_id": "rain_essentials",
        "urgency":     "medium",
    },
    "calendar_event": {
        "goal_type":   "kit",
        "category":    "grocery",
        "template_id": "snacks_kit",
        "urgency":     "medium",
    },
}


class UnknownEventTypeError(ValueError):
    """Raised when event_type is not in the rule table."""


# ---------------------------------------------------------------------------
# Payload extractors — pull attributes from each event's payload dict
# ---------------------------------------------------------------------------

def _flight_attributes(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "depart":       payload.get("depart"),
        "dest":         payload.get("dest"),
        "duration_hrs": payload.get("duration_hrs"),
        "date":         payload.get("date"),
        "template_id":  "kit_travel",
    }


def _rain_attributes(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "forecast":    payload.get("forecast", "rain"),
        "location":    payload.get("location"),
        "template_id": "rain_essentials",
    }


def _calendar_attributes(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "event_title": payload.get("title", "event"),
        "date":        payload.get("date"),
        "template_id": "snacks_kit",
    }


_PAYLOAD_EXTRACTORS = {
    "flight":         _flight_attributes,
    "rain_forecast":  _rain_attributes,
    "calendar_event": _calendar_attributes,
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def to_intent(event: dict[str, Any]) -> IntentSpec:
    """Map a mocked ambient event dict to an IntentSpec.

    Parameters
    ----------
    event : dict
        Must contain keys: "event_type" (str), "timestamp" (str),
        "payload" (dict).  Unknown event_type raises UnknownEventTypeError.

    Returns
    -------
    IntentSpec
        signal_mocked=True is always set (INV-09).
        goal_type is always "kit" for the current rule table.

    Raises
    ------
    UnknownEventTypeError
        If event["event_type"] is not in the rule table.
    """
    event_type: str = event.get("event_type", "").lower()
    payload: dict[str, Any] = event.get("payload", {})
    timestamp: str = event.get("timestamp", "")

    rule = _EVENT_RULES.get(event_type)
    if rule is None:
        raise UnknownEventTypeError(
            f"Unknown event_type '{event_type}'. "
            f"Supported: {sorted(_EVENT_RULES.keys())}"
        )

    extract_attrs = _PAYLOAD_EXTRACTORS[event_type]
    attributes = extract_attrs(payload)
    attributes["timestamp"] = timestamp  # always include for traceability

    raw_input = f"ambient:{event_type}:{timestamp}"

    return IntentSpec(
        source="ambient",
        raw_input=raw_input,
        goal_type=rule["goal_type"],        # type: ignore[arg-type]
        category=rule["category"],
        attributes=attributes,
        constraints=Constraints(),          # no user-supplied constraints for ambient
        owned_items=[],
        urgency=rule["urgency"],            # type: ignore[arg-type]
        signal_mocked=True,                 # INV-09: always declare the signal is mocked
    )
