"""tests/test_adapters.py — tests for all three intent adapters.

All tests use FakeGateway — no real LLM or network calls.

Covers:
  - typed adapter returns a valid IntentSpec with correct fields
  - page adapter returns goal_type="recipe", category="grocery"
  - page adapter works with pasted HTML (no live network)
  - page adapter populates dietary_flags and servings from AI response
  - ambient adapter maps each event_type to the correct IntentSpec fields
  - ambient adapter always sets signal_mocked=True (INV-09)
  - all three adapters return IntentSpec, never a raw dict
  - unknown ambient event_type raises UnknownEventTypeError
"""

from __future__ import annotations

import pytest

from app.ai.gateway import FakeGateway
from app.adapters import typed as typed_adapter
from app.adapters import page as page_adapter
from app.adapters import ambient as ambient_adapter
from app.adapters.ambient import UnknownEventTypeError
from app.contracts import IntentSpec


# ---------------------------------------------------------------------------
# Shared canned AI responses
# ---------------------------------------------------------------------------

_CHARGER_INTENT_DICT = {
    "source": "typed",
    "raw_input": "my MacBook charger broke",
    "goal_type": "replacement",
    "category": "electronics",
    "attributes": {"device": "MacBook Pro 14 2023"},
    "constraints": {
        "budget_total": None,
        "currency": "USD",
        "dietary": [],
        "servings": None,
        "deadline": None,
        "compatibility_target": {"connector": "USB-C", "min_wattage": 96},
    },
    "owned_items": [],
    "urgency": "high",
}

_PASTA_INTENT_DICT = {
    "source": "typed",
    "raw_input": "pasta for 4 tonight",
    "goal_type": "recipe",
    "category": "grocery",
    "attributes": {"dish": "pasta"},
    "constraints": {
        "budget_total": 30.0,
        "currency": "USD",
        "dietary": ["vegetarian"],
        "servings": 4,
        "deadline": "tonight",
        "compatibility_target": None,
    },
    "owned_items": [],
    "urgency": "high",
}

# What the page-recipe AI would return for a spaghetti pomodoro recipe page
_PAGE_RECIPE_DICT = {
    "recipe_name": "Spaghetti Pomodoro",
    "servings": 4,
    "dietary_flags": ["vegetarian"],
    "ingredients": [
        {"name": "spaghetti", "quantity": 400, "unit": "g"},
        {"name": "canned tomatoes", "quantity": 800, "unit": "g"},
        {"name": "garlic", "quantity": 3, "unit": "cloves"},
        {"name": "fresh basil", "quantity": None, "unit": None},
    ],
    "owned_items": ["olive oil", "salt", "pepper"],
}

_CANNED_HTML = """
<html><body>
<h1>Spaghetti Pomodoro</h1>
<p>Serves 4. A classic vegetarian Italian pasta.</p>
<ul>
  <li>400g spaghetti</li>
  <li>800g canned tomatoes</li>
  <li>3 cloves garlic</li>
  <li>Fresh basil leaves</li>
</ul>
<p>Pantry: olive oil, salt, pepper</p>
</body></html>
"""


# ---------------------------------------------------------------------------
# Typed adapter
# ---------------------------------------------------------------------------

def test_typed_adapter_returns_intent_spec() -> None:
    gw = FakeGateway(json_fixture=_CHARGER_INTENT_DICT)
    spec = typed_adapter.to_intent("my MacBook charger broke", gateway=gw)
    assert isinstance(spec, IntentSpec)


def test_typed_adapter_charger_goal_type() -> None:
    gw = FakeGateway(json_fixture=_CHARGER_INTENT_DICT)
    spec = typed_adapter.to_intent("my MacBook charger broke", gateway=gw)
    assert spec.goal_type == "replacement"


def test_typed_adapter_charger_category() -> None:
    gw = FakeGateway(json_fixture=_CHARGER_INTENT_DICT)
    spec = typed_adapter.to_intent("my MacBook charger broke", gateway=gw)
    assert spec.category == "electronics"


def test_typed_adapter_charger_compatibility_target() -> None:
    gw = FakeGateway(json_fixture=_CHARGER_INTENT_DICT)
    spec = typed_adapter.to_intent("my MacBook charger broke", gateway=gw)
    ct = spec.constraints.compatibility_target
    assert ct is not None
    assert ct.connector == "USB-C"
    assert ct.min_wattage == 96


def test_typed_adapter_source_is_typed() -> None:
    gw = FakeGateway(json_fixture=_CHARGER_INTENT_DICT)
    spec = typed_adapter.to_intent("my MacBook charger broke", gateway=gw)
    assert spec.source == "typed"


def test_typed_adapter_pasta_dietary_and_servings() -> None:
    gw = FakeGateway(json_fixture=_PASTA_INTENT_DICT)
    spec = typed_adapter.to_intent("pasta for 4 tonight", gateway=gw)
    assert "vegetarian" in spec.constraints.dietary
    assert spec.constraints.servings == 4


# ---------------------------------------------------------------------------
# Page adapter
# ---------------------------------------------------------------------------

def test_page_adapter_returns_intent_spec() -> None:
    gw = FakeGateway(json_fixture=_PAGE_RECIPE_DICT)
    spec = page_adapter.to_intent(_CANNED_HTML, gateway=gw)
    assert isinstance(spec, IntentSpec)


def test_page_adapter_goal_type_is_recipe() -> None:
    gw = FakeGateway(json_fixture=_PAGE_RECIPE_DICT)
    spec = page_adapter.to_intent(_CANNED_HTML, gateway=gw)
    assert spec.goal_type == "recipe"


def test_page_adapter_category_is_grocery() -> None:
    gw = FakeGateway(json_fixture=_PAGE_RECIPE_DICT)
    spec = page_adapter.to_intent(_CANNED_HTML, gateway=gw)
    assert spec.category == "grocery"


def test_page_adapter_source_is_page() -> None:
    gw = FakeGateway(json_fixture=_PAGE_RECIPE_DICT)
    spec = page_adapter.to_intent(_CANNED_HTML, gateway=gw)
    assert spec.source == "page"


def test_page_adapter_populates_dietary_flags() -> None:
    gw = FakeGateway(json_fixture=_PAGE_RECIPE_DICT)
    spec = page_adapter.to_intent(_CANNED_HTML, gateway=gw)
    assert "vegetarian" in spec.constraints.dietary


def test_page_adapter_populates_servings() -> None:
    gw = FakeGateway(json_fixture=_PAGE_RECIPE_DICT)
    spec = page_adapter.to_intent(_CANNED_HTML, gateway=gw)
    assert spec.constraints.servings == 4


def test_page_adapter_populates_owned_items() -> None:
    gw = FakeGateway(json_fixture=_PAGE_RECIPE_DICT)
    spec = page_adapter.to_intent(_CANNED_HTML, gateway=gw)
    assert "olive oil" in spec.owned_items


def test_page_adapter_populates_dish_attribute() -> None:
    gw = FakeGateway(json_fixture=_PAGE_RECIPE_DICT)
    spec = page_adapter.to_intent(_CANNED_HTML, gateway=gw)
    assert spec.attributes.get("dish") == "Spaghetti Pomodoro"


def test_page_adapter_passes_page_text_to_gateway_not_html_tags() -> None:
    """The gateway should receive stripped text, not raw HTML tags."""
    gw = FakeGateway(json_fixture=_PAGE_RECIPE_DICT)
    page_adapter.to_intent(_CANNED_HTML, gateway=gw)
    assert len(gw.json_calls) == 1
    user_msg = gw.json_calls[0]["user"]
    # Raw HTML tags must be stripped
    assert "<html>" not in user_msg
    assert "<ul>" not in user_msg
    # But the content should be there
    assert "spaghetti" in user_msg.lower() or "Spaghetti" in user_msg


def test_page_adapter_no_product_selection_in_output() -> None:
    """Page adapter must not return product SKUs or catalog references."""
    gw = FakeGateway(json_fixture=_PAGE_RECIPE_DICT)
    spec = page_adapter.to_intent(_CANNED_HTML, gateway=gw)
    # No SKU patterns in any field
    import json
    serialised = json.dumps(spec.model_dump())
    assert "sku_" not in serialised, "Page adapter output must not contain SKU references"


# ---------------------------------------------------------------------------
# Ambient adapter — flight event
# ---------------------------------------------------------------------------

_FLIGHT_EVENT = {
    "event_type": "flight",
    "timestamp": "2026-06-14T08:00:00Z",
    "payload": {
        "depart": "BLR",
        "dest": "DEL",
        "duration_hrs": 2,
        "date": "tomorrow",
    },
}

def test_ambient_flight_returns_intent_spec() -> None:
    spec = ambient_adapter.to_intent(_FLIGHT_EVENT)
    assert isinstance(spec, IntentSpec)


def test_ambient_flight_goal_type_is_kit() -> None:
    spec = ambient_adapter.to_intent(_FLIGHT_EVENT)
    assert spec.goal_type == "kit"


def test_ambient_flight_category_is_travel() -> None:
    spec = ambient_adapter.to_intent(_FLIGHT_EVENT)
    assert spec.category == "travel"


def test_ambient_flight_signal_mocked_is_true() -> None:
    """signal_mocked MUST be True for all ambient intents (INV-09)."""
    spec = ambient_adapter.to_intent(_FLIGHT_EVENT)
    assert spec.signal_mocked is True


def test_ambient_flight_source_is_ambient() -> None:
    spec = ambient_adapter.to_intent(_FLIGHT_EVENT)
    assert spec.source == "ambient"


def test_ambient_flight_attributes_contain_payload() -> None:
    spec = ambient_adapter.to_intent(_FLIGHT_EVENT)
    assert spec.attributes.get("depart") == "BLR"
    assert spec.attributes.get("dest") == "DEL"


# ---------------------------------------------------------------------------
# Ambient adapter — rain_forecast event
# ---------------------------------------------------------------------------

_RAIN_EVENT = {
    "event_type": "rain_forecast",
    "timestamp": "2026-06-15T06:00:00Z",
    "payload": {"forecast": "heavy rain", "location": "Mumbai"},
}

def test_ambient_rain_returns_intent_spec() -> None:
    spec = ambient_adapter.to_intent(_RAIN_EVENT)
    assert isinstance(spec, IntentSpec)


def test_ambient_rain_category_is_grocery() -> None:
    spec = ambient_adapter.to_intent(_RAIN_EVENT)
    assert spec.category == "grocery"


def test_ambient_rain_signal_mocked_is_true() -> None:
    assert ambient_adapter.to_intent(_RAIN_EVENT).signal_mocked is True


# ---------------------------------------------------------------------------
# Ambient adapter — calendar_event
# ---------------------------------------------------------------------------

_CALENDAR_EVENT = {
    "event_type": "calendar_event",
    "timestamp": "2026-06-14T18:00:00Z",
    "payload": {"title": "team dinner", "date": "tonight"},
}

def test_ambient_calendar_returns_intent_spec() -> None:
    spec = ambient_adapter.to_intent(_CALENDAR_EVENT)
    assert isinstance(spec, IntentSpec)


def test_ambient_calendar_goal_type_is_kit() -> None:
    spec = ambient_adapter.to_intent(_CALENDAR_EVENT)
    assert spec.goal_type == "kit"


def test_ambient_calendar_signal_mocked_is_true() -> None:
    assert ambient_adapter.to_intent(_CALENDAR_EVENT).signal_mocked is True


def test_ambient_calendar_attributes_contain_event_title() -> None:
    spec = ambient_adapter.to_intent(_CALENDAR_EVENT)
    assert spec.attributes.get("event_title") == "team dinner"


# ---------------------------------------------------------------------------
# Ambient adapter — unknown event_type
# ---------------------------------------------------------------------------

def test_ambient_unknown_event_type_raises() -> None:
    with pytest.raises(UnknownEventTypeError, match="Unknown event_type"):
        ambient_adapter.to_intent({"event_type": "earthquake", "payload": {}})


# ---------------------------------------------------------------------------
# All three adapters return IntentSpec (not dict)
# ---------------------------------------------------------------------------

def test_all_adapters_return_intent_spec_not_dict() -> None:
    gw_typed = FakeGateway(json_fixture=_CHARGER_INTENT_DICT)
    gw_page = FakeGateway(json_fixture=_PAGE_RECIPE_DICT)

    typed_result  = typed_adapter.to_intent("my MacBook charger broke", gateway=gw_typed)
    page_result   = page_adapter.to_intent(_CANNED_HTML, gateway=gw_page)
    ambient_result = ambient_adapter.to_intent(_FLIGHT_EVENT)

    for result in (typed_result, page_result, ambient_result):
        assert isinstance(result, IntentSpec), (
            f"Expected IntentSpec, got {type(result).__name__}"
        )
        assert not isinstance(result, dict)
