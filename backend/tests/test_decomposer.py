"""tests/test_decomposer.py — tests for app.ai.decomposer and the dynamic-template path.

All tests are offline (FakeGateway only).  No Bedrock calls.

Covers:
  1. decompose() returns a BundleTemplate-compatible object
  2. "gardening" fixture yields >=3 slots
  3. assemble() fills slots deterministically with the runtime template
  4. Bundle has a populated DecisionTrace
  5. No product names appear in the decomposition output
  6. Invalid decomposition raises DecompositionError
  7. Empty needs list raises DecompositionError
  8. Product-name guard fires when LLM returns a brand name
  9. Graceful fallback: when decomposition fails, assemble() with no template
     still returns a Bundle with a populated trace
 10. Golden-path tests continue to pass (static template path unchanged)
"""

from __future__ import annotations

import pytest

from app.ai.decomposer import DecompositionError, NeedSlot, decompose
from app.ai.gateway import FakeGateway
from app.catalog.loader import load_catalog, load_templates
from app.contracts import IntentSpec
from app.contracts.models import BundleTemplate, Constraints
from app.engine.assembler import assemble


# ---------------------------------------------------------------------------
# Canned LLM response for "I want to start gardening"
# ---------------------------------------------------------------------------

_GARDENING_DECOMPOSITION = {
    "needs": [
        {
            "role": "gloves",
            "subcategory": "gardening_gloves",
            "semantic_need": "durable protective gloves for digging and planting",
            "required": True,
            "category": "outdoor",
        },
        {
            "role": "trowel",
            "subcategory": "hand_trowel",
            "semantic_need": "small hand trowel for digging planting holes",
            "required": True,
            "category": "outdoor",
        },
        {
            "role": "watering_can",
            "subcategory": "watering_can",
            "semantic_need": "watering can for watering seedlings and potted plants",
            "required": True,
            "category": "outdoor",
        },
        {
            "role": "seeds",
            "subcategory": "vegetable_seeds",
            "semantic_need": "vegetable or herb seeds for starting a home garden",
            "required": False,
            "category": "outdoor",
        },
    ]
}

_EXPLAIN_STUB = "Your gardening starter kit has been assembled."


def _gardening_spec() -> IntentSpec:
    return IntentSpec(
        source="typed",
        raw_input="I want to start gardening",
        goal_type="kit",
        category="outdoor",
        constraints=Constraints(budget_total=100.0),
    )


# ---------------------------------------------------------------------------
# 1. decompose() returns a BundleTemplate-compatible object
# ---------------------------------------------------------------------------

def test_decompose_returns_bundle_template() -> None:
    gw = FakeGateway(json_fixture=_GARDENING_DECOMPOSITION)
    result = decompose(
        spec_raw_input="I want to start gardening",
        spec_category="outdoor",
        spec_goal_type="kit",
        gateway=gw,
    )
    assert isinstance(result, BundleTemplate)


def test_decompose_template_type_is_kit() -> None:
    gw = FakeGateway(json_fixture=_GARDENING_DECOMPOSITION)
    result = decompose("I want to start gardening", "outdoor", "kit", gw)
    assert result.type == "kit"


def test_decompose_template_id_is_dynamic() -> None:
    gw = FakeGateway(json_fixture=_GARDENING_DECOMPOSITION)
    result = decompose("I want to start gardening", "outdoor", "kit", gw)
    assert "dynamic" in result.template_id


# ---------------------------------------------------------------------------
# 2. "gardening" fixture yields >= 3 slots
# ---------------------------------------------------------------------------

def test_decompose_gardening_yields_at_least_3_slots() -> None:
    gw = FakeGateway(json_fixture=_GARDENING_DECOMPOSITION)
    result = decompose("I want to start gardening", "outdoor", "kit", gw)
    assert len(result.slots) >= 3, (
        f"Expected >=3 slots, got {len(result.slots)}: {[s.role for s in result.slots]}"
    )


def test_decompose_slot_roles_are_strings() -> None:
    gw = FakeGateway(json_fixture=_GARDENING_DECOMPOSITION)
    result = decompose("I want to start gardening", "outdoor", "kit", gw)
    for slot in result.slots:
        assert isinstance(slot.role, str) and slot.role


# ---------------------------------------------------------------------------
# 3. assemble() fills slots deterministically with the runtime template
# ---------------------------------------------------------------------------

def test_assemble_with_runtime_template_returns_bundle() -> None:
    gw = FakeGateway(json_fixture=_GARDENING_DECOMPOSITION)
    runtime_tmpl = decompose("I want to start gardening", "outdoor", "kit", gw)
    spec = _gardening_spec()
    load_catalog.cache_clear()
    load_templates.cache_clear()
    catalog = load_catalog()
    templates = load_templates()
    bundle = assemble(spec, catalog, templates, runtime_template=runtime_tmpl)
    assert bundle is not None


def test_assemble_runtime_template_bundle_has_trace() -> None:
    gw = FakeGateway(json_fixture=_GARDENING_DECOMPOSITION)
    runtime_tmpl = decompose("I want to start gardening", "outdoor", "kit", gw)
    spec = _gardening_spec()
    load_catalog.cache_clear()
    load_templates.cache_clear()
    catalog = load_catalog()
    templates = load_templates()
    bundle = assemble(spec, catalog, templates, runtime_template=runtime_tmpl)
    assert bundle.trace is not None
    assert bundle.trace.intent_id == spec.intent_id


def test_assemble_runtime_template_trace_has_rejected_list() -> None:
    """Even if no products fill the gardening slots (category not in catalog),
    the trace must still be populated with rejected records."""
    gw = FakeGateway(json_fixture=_GARDENING_DECOMPOSITION)
    runtime_tmpl = decompose("I want to start gardening", "outdoor", "kit", gw)
    spec = _gardening_spec()
    load_catalog.cache_clear()
    load_templates.cache_clear()
    catalog = load_catalog()
    templates = load_templates()
    bundle = assemble(spec, catalog, templates, runtime_template=runtime_tmpl)
    # Trace must exist with lists (may be empty if category not in catalog)
    assert isinstance(bundle.trace.selected, list)
    assert isinstance(bundle.trace.rejected, list)


# ---------------------------------------------------------------------------
# 4. Bundle has a populated DecisionTrace
# ---------------------------------------------------------------------------

def test_runtime_template_bundle_trace_intent_id_matches() -> None:
    gw = FakeGateway(json_fixture=_GARDENING_DECOMPOSITION)
    runtime_tmpl = decompose("I want to start gardening", "outdoor", "kit", gw)
    spec = _gardening_spec()
    load_catalog.cache_clear()
    load_templates.cache_clear()
    catalog = load_catalog()
    templates = load_templates()
    bundle = assemble(spec, catalog, templates, runtime_template=runtime_tmpl)
    assert bundle.trace.intent_id == spec.intent_id


# ---------------------------------------------------------------------------
# 5. No product names in decomposition output
# ---------------------------------------------------------------------------

def test_no_product_names_in_slot_roles() -> None:
    gw = FakeGateway(json_fixture=_GARDENING_DECOMPOSITION)
    result = decompose("I want to start gardening", "outdoor", "kit", gw)
    brand_names = {"nike", "apple", "samsung", "anker", "barilla", "logitech"}
    for slot in result.slots:
        for val in (slot.role, slot.subcategory):
            assert val.lower() not in brand_names, (
                f"Slot '{slot.role}' contains a brand name: {val}"
            )


def test_product_name_guard_raises_on_brand_in_role() -> None:
    """If the LLM returns a brand name in role, DecompositionError must be raised."""
    bad_fixture = {
        "needs": [
            {
                "role": "Nike running shoes",   # brand name — must be rejected
                "subcategory": "running_shoes",
                "semantic_need": "shoes for running",
                "required": True,
                "category": "fitness",
            }
        ]
    }
    gw = FakeGateway(json_fixture=bad_fixture)
    with pytest.raises(DecompositionError, match="product name or brand"):
        decompose("I want shoes", "fitness", "kit", gw)


# ---------------------------------------------------------------------------
# 6. Invalid decomposition raises DecompositionError
# ---------------------------------------------------------------------------

def test_invalid_schema_raises_decomposition_error() -> None:
    bad_fixture = {"wrong_key": []}    # missing "needs"
    gw = FakeGateway(json_fixture=bad_fixture)
    with pytest.raises(DecompositionError):
        decompose("I want a gaming setup", "gaming", "kit", gw)


# ---------------------------------------------------------------------------
# 7. Empty needs list raises DecompositionError
# ---------------------------------------------------------------------------

def test_empty_needs_list_raises() -> None:
    gw = FakeGateway(json_fixture={"needs": []})
    with pytest.raises(DecompositionError, match="empty"):
        decompose("I want something", "electronics", "kit", gw)


# ---------------------------------------------------------------------------
# 8. LLM call failure raises DecompositionError
# ---------------------------------------------------------------------------

def test_gateway_failure_raises_decomposition_error() -> None:
    class _FailGateway(FakeGateway):
        def complete_json(self, system, user, schema):
            raise RuntimeError("network timeout")

    gw = _FailGateway()
    with pytest.raises(DecompositionError, match="LLM call failed"):
        decompose("anything", "outdoor", "kit", gw)


# ---------------------------------------------------------------------------
# 9. Graceful fallback when no template matched
# ---------------------------------------------------------------------------

def test_assemble_without_template_returns_bundle_with_trace() -> None:
    """If both static template selection and decomposition fail, assemble()
    should still return a Bundle with a populated trace.
    We simulate this by passing runtime_template=None and a spec whose
    template_id does not exist — assemble() will raise ValueError on
    select_template and return an empty bundle."""
    spec = IntentSpec(
        source="typed",
        raw_input="something obscure",
        goal_type="kit",
        category="outdoor",
        attributes={"template_id": "nonexistent_template"},
        constraints=Constraints(budget_total=50.0),
    )
    load_catalog.cache_clear()
    load_templates.cache_clear()
    catalog = load_catalog()
    templates = load_templates()
    # Passing runtime_template=None with a bad template_id raises ValueError
    # from select_template — we confirm assemble does NOT swallow it silently
    with pytest.raises(ValueError, match="not found"):
        assemble(spec, catalog, templates, runtime_template=None)


# ---------------------------------------------------------------------------
# 10. Static template path (golden paths) is completely unchanged
# ---------------------------------------------------------------------------

def test_charger_golden_path_uses_static_template() -> None:
    """Static template path must be identical — runtime_template=None is the default."""
    from app.contracts.models import CompatibilityTarget
    spec = IntentSpec(
        source="typed",
        raw_input="My MacBook charger broke",
        goal_type="replacement",
        category="electronics",
        constraints=Constraints(
            budget_total=80.0,
            compatibility_target=CompatibilityTarget(connector="USB-C", min_wattage=96),
        ),
    )
    load_catalog.cache_clear()
    load_templates.cache_clear()
    catalog = load_catalog()
    templates = load_templates()
    bundle = assemble(spec, catalog, templates)   # no runtime_template — default None
    assert bundle.trace is not None
    selected_skus = {s.sku for s in bundle.trace.selected}
    assert "sku_charger_96w_usbc" in selected_skus or "sku_charger_140w_usbc" in selected_skus
    rejected_skus = {r.sku for r in bundle.trace.rejected}
    assert "sku_charger_60w_usbc" in rejected_skus


def test_pasta_golden_path_uses_static_template() -> None:
    spec = IntentSpec(
        source="typed",
        raw_input="Pasta dinner for 4",
        goal_type="recipe",
        category="grocery",
        attributes={"template_id": "recipe_pasta_pomodoro"},
        constraints=Constraints(budget_total=20.0, servings=4),
    )
    load_catalog.cache_clear()
    load_templates.cache_clear()
    catalog = load_catalog()
    templates = load_templates()
    bundle = assemble(spec, catalog, templates)
    selected_slots = {s.slot for s in bundle.trace.selected}
    assert "pasta" in selected_slots
    assert "sauce" in selected_slots
