"""tests/test_contracts.py — serialisation / validation tests for app.contracts models.

These tests carry NO business logic — they simply verify that valid instances
round-trip correctly and that invalid data is rejected at the Pydantic layer.
"""

import pytest
from pydantic import ValidationError

from app.contracts import (
    Bundle,
    BundleTemplate,
    CompatibilityTarget,
    ConfirmRequest,
    ConfirmResponse,
    Constraints,
    DecisionTrace,
    BundleTotals,
    IntentRequest,
    IntentSpec,
    Product,
    RejectedItem,
    SelectedItem,
    Slot,
)


# ---------------------------------------------------------------------------
# Test 1 — IntentSpec: valid typed input round-trips correctly
# ---------------------------------------------------------------------------

def test_intent_spec_typed_roundtrip() -> None:
    spec = IntentSpec(
        source="typed",
        raw_input="pasta for 4 tonight, one veg",
        goal_type="recipe",
        category="grocery",
        attributes={"dish": "pasta"},
        constraints=Constraints(
            budget_total=30.0,
            dietary=["vegetarian"],
            servings=4,
            deadline="tonight",
        ),
        owned_items=["olive oil", "salt"],
        urgency="high",
    )
    data = spec.model_dump()
    restored = IntentSpec.model_validate(data)

    assert restored.source == "typed"
    assert restored.goal_type == "recipe"
    assert restored.constraints.budget_total == 30.0
    assert restored.constraints.dietary == ["vegetarian"]
    assert restored.constraints.servings == 4
    assert restored.owned_items == ["olive oil", "salt"]
    assert restored.urgency == "high"
    # intent_id is generated and must survive round-trip
    assert restored.intent_id == spec.intent_id


# ---------------------------------------------------------------------------
# Test 2 — IntentSpec: invalid source value is rejected
# ---------------------------------------------------------------------------

def test_intent_spec_invalid_source_rejected() -> None:
    with pytest.raises(ValidationError) as exc_info:
        IntentSpec(
            source="voice",          # not in Literal["typed","page","ambient"]
            raw_input="buy something",
            goal_type="single_item",
            category="electronics",
        )
    errors = exc_info.value.errors()
    assert any(e["loc"] == ("source",) for e in errors)


# ---------------------------------------------------------------------------
# Test 3 — Product: valid electronics item with compatibility fields
# ---------------------------------------------------------------------------

def test_product_charger_roundtrip() -> None:
    charger = Product(
        id="sku_charger_96w",
        title="Anker 96W USB-C Charger",
        category="electronics",
        subcategory="charger",
        price=29.99,
        rating=4.7,
        review_count=3200,
        availability="in_stock",
        delivery_eta_min=30,
        provides={"connector": "USB-C", "wattage": 96},
        tags=["charger", "usb-c", "laptop"],
    )
    data = charger.model_dump()
    restored = Product.model_validate(data)

    assert restored.id == "sku_charger_96w"
    assert restored.provides["connector"] == "USB-C"
    assert restored.provides["wattage"] == 96
    assert restored.availability == "in_stock"
    assert restored.sponsored is False


def test_product_invalid_rating_rejected() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Product(
            id="sku_bad",
            title="Bad Product",
            category="grocery",
            subcategory="pasta",
            price=1.99,
            rating=6.0,           # > 5.0 — must be rejected
            review_count=10,
            availability="in_stock",
            delivery_eta_min=15,
        )
    errors = exc_info.value.errors()
    assert any(e["loc"] == ("rating",) for e in errors)


# ---------------------------------------------------------------------------
# Test 4 — DecisionTrace: selected + rejected items serialise correctly
# ---------------------------------------------------------------------------

def test_decision_trace_roundtrip() -> None:
    trace = DecisionTrace(
        intent_id="test-intent-001",
        selected=[
            SelectedItem(slot="charger", sku="sku_charger_96w", score=0.91,
                         reasons=["top rating", "correct wattage"]),
        ],
        rejected=[
            RejectedItem(slot="charger", sku="sku_charger_60w",
                         reason="below required wattage (60<96)"),
        ],
        totals=BundleTotals(price=29.99, budget=50.0, delivery_eta_min=30),
        constraints_satisfied=["budget", "compatibility"],
        time_ms=380.0,
    )
    data = trace.model_dump()
    restored = DecisionTrace.model_validate(data)

    assert restored.intent_id == "test-intent-001"
    assert len(restored.selected) == 1
    assert restored.selected[0].score == 0.91
    assert len(restored.rejected) == 1
    assert restored.rejected[0].reason == "below required wattage (60<96)"
    assert restored.totals.budget_exceeded is False


# ---------------------------------------------------------------------------
# Test 5 — BundleTemplate: recipe template with slots round-trips correctly
# ---------------------------------------------------------------------------

def test_bundle_template_recipe_roundtrip() -> None:
    template = BundleTemplate(
        template_id="recipe_pasta_pomodoro",
        type="recipe",
        servings_base=2,
        slots=[
            Slot(role="pasta", subcategory="pasta",
                 qty_per_serving=125, unit="g", required=True),
            Slot(role="sauce", subcategory="canned_tomato",
                 qty_per_serving=200, unit="g", required=True),
            Slot(role="cheese", subcategory="cheese",
                 qty_per_serving=20, unit="g", required=False,
                 dietary_substitutions={"vegan": "vegan_cheese"}),
        ],
    )
    data = template.model_dump()
    restored = BundleTemplate.model_validate(data)

    assert restored.template_id == "recipe_pasta_pomodoro"
    assert len(restored.slots) == 3
    assert restored.slots[2].required is False
    assert restored.slots[2].dietary_substitutions == {"vegan": "vegan_cheese"}


# ---------------------------------------------------------------------------
# Test 6 — CompatibilityTarget: extra fields allowed (open extension point)
# ---------------------------------------------------------------------------

def test_compatibility_target_extra_fields() -> None:
    target = CompatibilityTarget(connector="USB-C", min_wattage=96, voltage=20)
    assert target.connector == "USB-C"
    assert target.min_wattage == 96
    # extra field accessible via model_extra or attribute
    assert target.model_extra.get("voltage") == 20


# ---------------------------------------------------------------------------
# Test 7 — ConfirmResponse: order_id auto-generated; mock only (INV-08)
# ---------------------------------------------------------------------------

def test_confirm_response_mock() -> None:
    resp = ConfirmResponse(eta="30 min")
    assert resp.status == "confirmed"
    assert resp.order_id.startswith("ORD-")
    assert resp.eta == "30 min"


# ---------------------------------------------------------------------------
# Test 8 — IntentRequest: ambient source requires event field
# ---------------------------------------------------------------------------

def test_intent_request_ambient_roundtrip() -> None:
    req = IntentRequest(
        source="ambient",
        event={
            "event_type": "flight",
            "timestamp": "2026-06-14T08:00:00Z",
            "payload": {"depart": "BLR", "dest": "DEL", "duration_hrs": 2},
        },
    )
    data = req.model_dump()
    restored = IntentRequest.model_validate(data)
    assert restored.source == "ambient"
    assert restored.event["event_type"] == "flight"
    assert restored.raw_input is None
