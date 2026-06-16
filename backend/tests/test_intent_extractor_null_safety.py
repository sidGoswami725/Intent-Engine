"""tests/test_intent_extractor_null_safety.py — null-safety normaliser tests.

Covers the _normalise_model_output function and the full extract() pipeline
for Bedrock Nova-style responses that contain null where the schema expects
a dict or list.

All tests are offline (FakeGateway only).
"""

from __future__ import annotations

import pytest

from app.ai.gateway import FakeGateway
from app.ai.intent_extractor import IntentExtractionError, _normalise_model_output, extract
from app.contracts import IntentSpec


# ---------------------------------------------------------------------------
# _normalise_model_output — unit tests
# ---------------------------------------------------------------------------

class TestNormaliseModelOutput:
    """Direct tests of the normaliser, independent of the gateway."""

    def test_attributes_null_becomes_empty_dict(self) -> None:
        result = _normalise_model_output({"attributes": None})
        assert result["attributes"] == {}

    def test_attributes_missing_becomes_empty_dict(self) -> None:
        result = _normalise_model_output({})
        assert result["attributes"] == {}

    def test_attributes_existing_dict_untouched(self) -> None:
        result = _normalise_model_output({"attributes": {"device": "MacBook"}})
        assert result["attributes"] == {"device": "MacBook"}

    def test_owned_items_null_becomes_empty_list(self) -> None:
        result = _normalise_model_output({"owned_items": None})
        assert result["owned_items"] == []

    def test_owned_items_missing_becomes_empty_list(self) -> None:
        result = _normalise_model_output({})
        assert result["owned_items"] == []

    def test_owned_items_existing_list_untouched(self) -> None:
        result = _normalise_model_output({"owned_items": ["olive oil"]})
        assert result["owned_items"] == ["olive oil"]

    def test_constraints_null_becomes_empty_dict(self) -> None:
        result = _normalise_model_output({"constraints": None})
        assert isinstance(result["constraints"], dict)

    def test_constraints_missing_becomes_empty_dict(self) -> None:
        result = _normalise_model_output({})
        assert isinstance(result["constraints"], dict)

    def test_dietary_null_inside_constraints_becomes_empty_list(self) -> None:
        result = _normalise_model_output({"constraints": {"dietary": None}})
        assert result["constraints"]["dietary"] == []

    def test_dietary_missing_inside_constraints_becomes_empty_list(self) -> None:
        result = _normalise_model_output({"constraints": {}})
        assert result["constraints"]["dietary"] == []

    def test_dietary_existing_list_untouched(self) -> None:
        result = _normalise_model_output({"constraints": {"dietary": ["vegan"]}})
        assert result["constraints"]["dietary"] == ["vegan"]

    def test_compatibility_target_null_left_as_null(self) -> None:
        """compatibility_target is Optional — null is valid and must not be changed."""
        result = _normalise_model_output({"constraints": {"compatibility_target": None}})
        assert result["constraints"]["compatibility_target"] is None

    def test_non_null_values_never_overwritten(self) -> None:
        """Non-null values of any type must pass through unchanged."""
        d = {
            "attributes": {"k": "v"},
            "owned_items": ["salt"],
            "constraints": {
                "dietary": ["vegetarian"],
                "budget_total": 30.0,
            },
        }
        result = _normalise_model_output(d)
        assert result["attributes"] == {"k": "v"}
        assert result["owned_items"] == ["salt"]
        assert result["constraints"]["dietary"] == ["vegetarian"]
        assert result["constraints"]["budget_total"] == 30.0

    def test_original_dict_not_mutated(self) -> None:
        """Normaliser must not mutate its input."""
        original = {"attributes": None, "owned_items": None}
        _normalise_model_output(original)
        assert original["attributes"] is None
        assert original["owned_items"] is None

    def test_constraints_non_dict_reset_to_empty_dict(self) -> None:
        """If constraints is an unexpected type (e.g. a string), reset to {}."""
        result = _normalise_model_output({"constraints": "unexpected_string"})
        assert isinstance(result["constraints"], dict)


# ---------------------------------------------------------------------------
# Exact Bedrock Nova response for "My MacBook charger broke"
# ---------------------------------------------------------------------------

_NOVA_CHARGER_RESPONSE = {
    "goal_type": "replacement",
    "category": "electronics",
    "source": "typed",
    "raw_input": "My MacBook charger broke",
    "attributes": None,          # ← Nova returns null
    "constraints": {
        "budget_total": None,
        "currency": "USD",
        "dietary": None,         # ← Nova returns null
        "servings": None,
        "deadline": None,
        "compatibility_target": {
            "connector": "USB-C",
            "min_wattage": 96,
        },
    },
    "owned_items": None,         # ← Nova returns null
    "urgency": "high",
}


def test_bedrock_nova_charger_response_parses_without_error() -> None:
    """The exact Nova response shape must not raise IntentExtractionError."""
    gw = FakeGateway(json_fixture=_NOVA_CHARGER_RESPONSE)
    spec = extract("My MacBook charger broke", source="typed", gateway=gw)
    assert isinstance(spec, IntentSpec)


def test_bedrock_nova_charger_goal_type() -> None:
    gw = FakeGateway(json_fixture=_NOVA_CHARGER_RESPONSE)
    spec = extract("My MacBook charger broke", source="typed", gateway=gw)
    assert spec.goal_type == "replacement"


def test_bedrock_nova_charger_category() -> None:
    gw = FakeGateway(json_fixture=_NOVA_CHARGER_RESPONSE)
    spec = extract("My MacBook charger broke", source="typed", gateway=gw)
    assert spec.category == "electronics"


def test_bedrock_nova_charger_attributes_normalised_to_dict() -> None:
    gw = FakeGateway(json_fixture=_NOVA_CHARGER_RESPONSE)
    spec = extract("My MacBook charger broke", source="typed", gateway=gw)
    assert isinstance(spec.attributes, dict)


def test_bedrock_nova_charger_dietary_normalised_to_list() -> None:
    gw = FakeGateway(json_fixture=_NOVA_CHARGER_RESPONSE)
    spec = extract("My MacBook charger broke", source="typed", gateway=gw)
    assert isinstance(spec.constraints.dietary, list)
    assert spec.constraints.dietary == []


def test_bedrock_nova_charger_owned_items_normalised_to_list() -> None:
    gw = FakeGateway(json_fixture=_NOVA_CHARGER_RESPONSE)
    spec = extract("My MacBook charger broke", source="typed", gateway=gw)
    assert isinstance(spec.owned_items, list)
    assert spec.owned_items == []


def test_bedrock_nova_charger_compatibility_target_preserved() -> None:
    gw = FakeGateway(json_fixture=_NOVA_CHARGER_RESPONSE)
    spec = extract("My MacBook charger broke", source="typed", gateway=gw)
    ct = spec.constraints.compatibility_target
    assert ct is not None
    assert ct.connector == "USB-C"
    assert ct.min_wattage == 96


# ---------------------------------------------------------------------------
# Pasta response with all-null optional fields
# ---------------------------------------------------------------------------

_NOVA_PASTA_ALL_NULLS = {
    "goal_type": "recipe",
    "category": "grocery",
    "source": "typed",
    "raw_input": "pasta for 4 tonight",
    "attributes": None,
    "constraints": {
        "budget_total": 30.0,
        "currency": "USD",
        "dietary": None,
        "servings": 4,
        "deadline": "tonight",
        "compatibility_target": None,
    },
    "owned_items": None,
    "urgency": None,
}


def test_pasta_all_nulls_parses_without_error() -> None:
    gw = FakeGateway(json_fixture=_NOVA_PASTA_ALL_NULLS)
    spec = extract("pasta for 4 tonight", source="typed", gateway=gw)
    assert isinstance(spec, IntentSpec)
    assert spec.goal_type == "recipe"
    assert spec.constraints.servings == 4
    assert spec.constraints.dietary == []
    assert spec.attributes == {}
    assert spec.owned_items == []
    assert spec.urgency is None


# ---------------------------------------------------------------------------
# Constraints block entirely null
# ---------------------------------------------------------------------------

_NOVA_CONSTRAINTS_NULL = {
    "goal_type": "kit",
    "category": "travel",
    "source": "typed",
    "raw_input": "I have a flight tomorrow",
    "attributes": None,
    "constraints": None,   # ← entire constraints block is null
    "owned_items": None,
    "urgency": "high",
}


def test_constraints_null_parses_without_error() -> None:
    gw = FakeGateway(json_fixture=_NOVA_CONSTRAINTS_NULL)
    spec = extract("I have a flight tomorrow", source="typed", gateway=gw)
    assert isinstance(spec, IntentSpec)
    assert spec.constraints.dietary == []
    assert spec.constraints.budget_total is None
    assert spec.constraints.compatibility_target is None


# ---------------------------------------------------------------------------
# Existing golden-path tests must still pass after the change
# ---------------------------------------------------------------------------

_GOOD_CHARGER_DICT = {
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


def test_existing_well_formed_charger_dict_still_works() -> None:
    """Well-formed responses (existing golden paths) must be unaffected."""
    gw = FakeGateway(json_fixture=_GOOD_CHARGER_DICT)
    spec = extract("my MacBook charger broke", source="typed", gateway=gw)
    assert spec.goal_type == "replacement"
    assert spec.constraints.compatibility_target.min_wattage == 96


def test_invalid_goal_type_still_raises() -> None:
    """Validation errors that are genuine (bad enum value) must still raise."""
    bad = {**_NOVA_CHARGER_RESPONSE, "goal_type": "NOT_VALID"}
    gw = FakeGateway(json_fixture=bad)
    with pytest.raises(IntentExtractionError, match="does not match IntentSpec schema"):
        extract("My MacBook charger broke", source="typed", gateway=gw)
