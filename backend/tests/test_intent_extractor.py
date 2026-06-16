"""tests/test_intent_extractor.py — tests for app.ai.intent_extractor.extract().

All tests use FakeGateway — no real LLM calls.

Covers:
  - charger scenario: returned IntentSpec has correct goal_type, category,
    and constraints.compatibility_target (connector + min_wattage)
  - pasta scenario: returned IntentSpec has dietary=["vegetarian"], servings=4,
    goal_type="recipe", category="grocery"
  - source is always enforced by caller, not the model
  - raw_input is always the original string, regardless of model output
  - ValidationError from model dict raises IntentExtractionError
  - LLM call failure raises IntentExtractionError
  - extractor never imports catalog, engine, or product SKUs
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.ai.gateway import FakeGateway
from app.ai.intent_extractor import IntentExtractionError, extract
from app.contracts import IntentSpec


# ---------------------------------------------------------------------------
# Canned model responses (what a real LLM would return for these inputs)
# ---------------------------------------------------------------------------

_CHARGER_DICT = {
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
        "compatibility_target": {
            "connector": "USB-C",
            "min_wattage": 96,
        },
    },
    "owned_items": [],
    "urgency": "high",
}

_PASTA_DICT = {
    "source": "typed",
    "raw_input": "pasta for 4 tonight, one veg",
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


# ---------------------------------------------------------------------------
# Charger scenario
# ---------------------------------------------------------------------------

def test_charger_extract_returns_intent_spec() -> None:
    gw = FakeGateway(json_fixture=_CHARGER_DICT)
    spec = extract("my MacBook charger broke", source="typed", gateway=gw)
    assert isinstance(spec, IntentSpec)


def test_charger_goal_type_is_replacement() -> None:
    gw = FakeGateway(json_fixture=_CHARGER_DICT)
    spec = extract("my MacBook charger broke", source="typed", gateway=gw)
    assert spec.goal_type == "replacement"


def test_charger_category_is_electronics() -> None:
    gw = FakeGateway(json_fixture=_CHARGER_DICT)
    spec = extract("my MacBook charger broke", source="typed", gateway=gw)
    assert spec.category == "electronics"


def test_charger_compatibility_target_connector() -> None:
    gw = FakeGateway(json_fixture=_CHARGER_DICT)
    spec = extract("my MacBook charger broke", source="typed", gateway=gw)
    assert spec.constraints.compatibility_target is not None
    assert spec.constraints.compatibility_target.connector == "USB-C"


def test_charger_compatibility_target_min_wattage() -> None:
    gw = FakeGateway(json_fixture=_CHARGER_DICT)
    spec = extract("my MacBook charger broke", source="typed", gateway=gw)
    assert spec.constraints.compatibility_target is not None
    assert spec.constraints.compatibility_target.min_wattage == 96


def test_charger_urgency_is_high() -> None:
    gw = FakeGateway(json_fixture=_CHARGER_DICT)
    spec = extract("my MacBook charger broke", source="typed", gateway=gw)
    assert spec.urgency == "high"


# ---------------------------------------------------------------------------
# Pasta scenario
# ---------------------------------------------------------------------------

def test_pasta_extract_returns_intent_spec() -> None:
    gw = FakeGateway(json_fixture=_PASTA_DICT)
    spec = extract("pasta for 4 tonight, one veg", source="typed", gateway=gw)
    assert isinstance(spec, IntentSpec)


def test_pasta_goal_type_is_recipe() -> None:
    gw = FakeGateway(json_fixture=_PASTA_DICT)
    spec = extract("pasta for 4 tonight, one veg", source="typed", gateway=gw)
    assert spec.goal_type == "recipe"


def test_pasta_category_is_grocery() -> None:
    gw = FakeGateway(json_fixture=_PASTA_DICT)
    spec = extract("pasta for 4 tonight, one veg", source="typed", gateway=gw)
    assert spec.category == "grocery"


def test_pasta_dietary_contains_vegetarian() -> None:
    gw = FakeGateway(json_fixture=_PASTA_DICT)
    spec = extract("pasta for 4 tonight, one veg", source="typed", gateway=gw)
    assert "vegetarian" in spec.constraints.dietary


def test_pasta_servings_is_4() -> None:
    gw = FakeGateway(json_fixture=_PASTA_DICT)
    spec = extract("pasta for 4 tonight, one veg", source="typed", gateway=gw)
    assert spec.constraints.servings == 4


def test_pasta_deadline_is_tonight() -> None:
    gw = FakeGateway(json_fixture=_PASTA_DICT)
    spec = extract("pasta for 4 tonight, one veg", source="typed", gateway=gw)
    assert spec.constraints.deadline == "tonight"


def test_pasta_no_compatibility_target() -> None:
    gw = FakeGateway(json_fixture=_PASTA_DICT)
    spec = extract("pasta for 4 tonight, one veg", source="typed", gateway=gw)
    assert spec.constraints.compatibility_target is None


# ---------------------------------------------------------------------------
# Source enforcement — caller-supplied source is authoritative
# ---------------------------------------------------------------------------

def test_source_is_always_enforced_by_caller() -> None:
    """Even if the model returns source="ambient", the caller's source wins."""
    fixture = {**_CHARGER_DICT, "source": "ambient"}  # model tries to override
    gw = FakeGateway(json_fixture=fixture)
    spec = extract("my MacBook charger broke", source="typed", gateway=gw)
    assert spec.source == "typed"


def test_raw_input_is_always_original_string() -> None:
    """raw_input in IntentSpec must always be the string passed to extract()."""
    fixture = {**_CHARGER_DICT, "raw_input": "something different"}
    gw = FakeGateway(json_fixture=fixture)
    spec = extract("my MacBook charger broke", source="typed", gateway=gw)
    assert spec.raw_input == "my MacBook charger broke"


# ---------------------------------------------------------------------------
# Context forwarding
# ---------------------------------------------------------------------------

def test_context_is_included_in_gateway_call() -> None:
    """When context is passed, the user message sent to the gateway must
    include it — verified via FakeGateway call log."""
    gw = FakeGateway(json_fixture=_PASTA_DICT)
    extract(
        "pasta for 4 tonight, one veg",
        source="typed",
        gateway=gw,
        context={"page_title": "Classic Italian Pasta", "page_url": "https://example.com"},
    )
    assert len(gw.json_calls) == 1
    user_msg = gw.json_calls[0]["user"]
    assert "Classic Italian Pasta" in user_msg
    assert "https://example.com" in user_msg


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------

def test_invalid_model_dict_raises_intent_extraction_error() -> None:
    """A dict that fails IntentSpec validation must raise IntentExtractionError."""
    bad_fixture = {
        "source": "typed",
        "raw_input": "x",
        "goal_type": "NOT_A_VALID_GOAL_TYPE",   # invalid Literal
        "category": "electronics",
    }
    gw = FakeGateway(json_fixture=bad_fixture)
    with pytest.raises(IntentExtractionError, match="does not match IntentSpec schema"):
        extract("x", source="typed", gateway=gw)


def test_gateway_exception_raises_intent_extraction_error() -> None:
    """If the gateway itself raises, IntentExtractionError must be raised."""

    class BrokenGateway(FakeGateway):
        def complete_json(self, system, user, schema):
            raise RuntimeError("network timeout")

    gw = BrokenGateway()
    with pytest.raises(IntentExtractionError, match="LLM call failed"):
        extract("anything", source="typed", gateway=gw)


# ---------------------------------------------------------------------------
# Gateway call inspection — prompt is used, schema is passed
# ---------------------------------------------------------------------------

def test_extract_calls_complete_json_once() -> None:
    gw = FakeGateway(json_fixture=_CHARGER_DICT)
    extract("my MacBook charger broke", source="typed", gateway=gw)
    assert len(gw.json_calls) == 1


def test_extract_passes_non_empty_system_prompt() -> None:
    gw = FakeGateway(json_fixture=_CHARGER_DICT)
    extract("my MacBook charger broke", source="typed", gateway=gw)
    system = gw.json_calls[0]["system"]
    assert len(system) > 50, "system prompt appears too short / empty"


def test_extract_passes_non_empty_schema() -> None:
    gw = FakeGateway(json_fixture=_CHARGER_DICT)
    extract("my MacBook charger broke", source="typed", gateway=gw)
    schema = gw.json_calls[0]["schema"]
    assert isinstance(schema, dict) and schema, "schema must be a non-empty dict"


# ---------------------------------------------------------------------------
# Boundary: extractor must NOT import catalog, engine, or product IDs
# ---------------------------------------------------------------------------

def test_intent_extractor_does_not_import_catalog_or_engine() -> None:
    """app.ai.intent_extractor must not import app.catalog or app.engine."""
    extractor_path = (
        Path(__file__).parent.parent / "app" / "ai" / "intent_extractor.py"
    )
    source = extractor_path.read_text(encoding="utf-8")

    try:
        tree = ast.parse(source)
    except SyntaxError:
        pytest.fail("intent_extractor.py has a syntax error")

    forbidden = ("app.catalog", "app.engine")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                for f in forbidden:
                    assert not alias.name.startswith(f), (
                        f"intent_extractor imports forbidden module: {alias.name}"
                    )
        elif isinstance(node, ast.ImportFrom) and node.module:
            for f in forbidden:
                assert not node.module.startswith(f), (
                    f"intent_extractor imports forbidden module: {node.module}"
                )
