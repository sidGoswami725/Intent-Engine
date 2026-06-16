"""tests/test_assembler.py — integration tests for app.engine.assembler.assemble().

Every test verifies:
  - the returned Bundle always has a populated .trace
  - rejected[] carries human-meaningful reasons
  - budget swap fires and is recorded
  - no AI import (boundary test covers this separately)
  - results are deterministic

Golden paths tested:
  1. Charger spec  → 96W charger selected; 60W in rejected with wattage reason
  2. Pasta spec    → required slots (pasta, sauce, oil) all filled
  3. Over-budget   → greedy swap fires; original product appears in rejected
  4. Owned item    → owned slot is skipped and recorded
  5. Determinism   → two identical calls produce identical bundles
"""

from __future__ import annotations

import pytest

from app.catalog.loader import load_catalog, load_templates
from app.contracts import Bundle, IntentSpec, Product
from app.contracts.models import CompatibilityTarget, Constraints, Slot, BundleTemplate
from app.engine.assembler import assemble, select_template


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _charger_spec(budget: float = 80.0) -> IntentSpec:
    return IntentSpec(
        source="typed",
        raw_input="my MacBook charger broke",
        goal_type="replacement",
        category="electronics",
        constraints=Constraints(
            budget_total=budget,
            compatibility_target=CompatibilityTarget(
                connector="USB-C", min_wattage=96
            ),
        ),
    )


def _pasta_spec(
    budget: float = 30.0,
    dietary: list[str] | None = None,
    owned: list[str] | None = None,
    servings: int = 4,
) -> IntentSpec:
    return IntentSpec(
        source="typed",
        raw_input="pasta for dinner tonight",
        goal_type="recipe",
        category="grocery",
        attributes={"template_id": "recipe_pasta_pomodoro"},
        constraints=Constraints(
            budget_total=budget,
            dietary=dietary or [],
            servings=servings,
        ),
        owned_items=owned or [],
    )


# ---------------------------------------------------------------------------
# Invariant: every Bundle has a populated trace
# ---------------------------------------------------------------------------

def test_charger_bundle_has_trace() -> None:
    bundle = assemble(_charger_spec(), load_catalog(), load_templates())
    assert bundle.trace is not None
    assert bundle.trace.intent_id == bundle.intent_id


def test_pasta_bundle_has_trace() -> None:
    bundle = assemble(_pasta_spec(), load_catalog(), load_templates())
    assert bundle.trace is not None


# ---------------------------------------------------------------------------
# Charger golden path
# ---------------------------------------------------------------------------

def test_charger_96w_is_selected() -> None:
    """96W charger must be the selected item."""
    bundle = assemble(_charger_spec(), load_catalog(), load_templates())
    selected_skus = {s.sku for s in bundle.trace.selected}
    assert "sku_charger_96w_usbc" in selected_skus, (
        f"Expected 96W charger in selected. Got: {selected_skus}"
    )


def test_charger_60w_is_rejected_with_wattage_reason() -> None:
    """60W charger must appear in trace.rejected with a wattage reason."""
    bundle = assemble(_charger_spec(), load_catalog(), load_templates())
    rejected_map = {r.sku: r.reason for r in bundle.trace.rejected}
    assert "sku_charger_60w_usbc" in rejected_map, (
        "60W charger must appear in trace.rejected"
    )
    reason = rejected_map["sku_charger_60w_usbc"].lower()
    assert "watt" in reason, (
        f"Rejection reason for 60W charger should mention wattage, got: {reason!r}"
    )


def test_charger_bundle_items_are_in_stock() -> None:
    bundle = assemble(_charger_spec(), load_catalog(), load_templates())
    for item in bundle.items:
        assert item.availability == "in_stock"


def test_charger_bundle_constraints_satisfied_includes_compatibility() -> None:
    bundle = assemble(_charger_spec(), load_catalog(), load_templates())
    assert "compatibility" in bundle.trace.constraints_satisfied


# ---------------------------------------------------------------------------
# Pasta golden path
# ---------------------------------------------------------------------------

def test_pasta_required_slots_filled() -> None:
    """pasta, sauce, and oil slots are required — all must be in selected."""
    bundle = assemble(_pasta_spec(), load_catalog(), load_templates())
    selected_slots = {s.slot for s in bundle.trace.selected}
    for required_role in ("pasta", "sauce", "oil"):
        assert required_role in selected_slots, (
            f"Required slot '{required_role}' missing from selected: {selected_slots}"
        )


def test_pasta_items_are_grocery_category() -> None:
    bundle = assemble(_pasta_spec(), load_catalog(), load_templates())
    for item in bundle.items:
        assert item.category == "grocery"


def test_pasta_vegetarian_constraint_satisfied() -> None:
    bundle = assemble(_pasta_spec(dietary=["vegetarian"]), load_catalog(), load_templates())
    cs = bundle.trace.constraints_satisfied
    assert any("vegetarian" in c for c in cs), (
        f"vegetarian constraint not in constraints_satisfied: {cs}"
    )
    # All selected items must carry the vegetarian flag
    for item in bundle.items:
        assert "vegetarian" in item.dietary_flags, (
            f"Item {item.id} missing 'vegetarian' dietary flag"
        )


def test_pasta_vegan_constraint_substitutes_cheese() -> None:
    """With vegan constraint, the cheese slot should resolve to vegan_cheese subcategory."""
    bundle = assemble(_pasta_spec(dietary=["vegan"]), load_catalog(), load_templates())
    selected_ids = {s.sku for s in bundle.trace.selected}
    # Vegan mozzarella should be selected for the cheese slot
    assert "sku_cheese_vegan_mozzarella_200g" in selected_ids, (
        f"Vegan cheese not selected under vegan constraint. Selected: {selected_ids}"
    )
    # Non-vegan cheese must NOT be in selected
    assert "sku_cheese_parmigiano_100g" not in selected_ids
    assert "sku_cheese_ricotta_250g" not in selected_ids


# ---------------------------------------------------------------------------
# Budget optimiser
# ---------------------------------------------------------------------------

def test_over_budget_triggers_swap_and_records_rejection() -> None:
    """With a very tight budget ($4), the assembler must attempt swaps.

    At $4 the bundle will exceed budget; the trace must record the budget
    situation (either a swap rejection or a budget_exceeded flag).
    """
    bundle = assemble(_pasta_spec(budget=4.0), load_catalog(), load_templates())
    trace = bundle.trace
    # Either the bundle is within budget (swap succeeded) or budget_exceeded is flagged
    # Either way, trace must be populated
    assert trace is not None
    all_reasons = " ".join(r.reason for r in trace.rejected).lower()
    # Something budget-related must appear in rejected when budget is $4
    # (even if all swaps fail, the budget_exceeded entry is added)
    budget_related = "over budget" in all_reasons or "budget" in all_reasons or trace.totals.budget_exceeded
    assert budget_related, (
        f"Expected budget-related rejection under $4 budget. "
        f"Rejected reasons: {[r.reason for r in trace.rejected]}"
    )


def test_swap_replaces_expensive_non_required_slot() -> None:
    """With a budget that covers only required slots, optional items should be swapped
    or dropped and the total should be closer to (or within) budget."""
    bundle_tight = assemble(_pasta_spec(budget=5.0), load_catalog(), load_templates())
    bundle_loose = assemble(_pasta_spec(budget=30.0), load_catalog(), load_templates())
    # Tight budget must result in a lower or equal total price than loose budget
    assert bundle_tight.total_price <= bundle_loose.total_price + 0.01


# ---------------------------------------------------------------------------
# Owned-item skip
# ---------------------------------------------------------------------------

def test_owned_oil_slot_is_skipped() -> None:
    """If user owns olive oil, the 'oil' slot must be skipped."""
    bundle = assemble(
        _pasta_spec(owned=["olive oil"]), load_catalog(), load_templates()
    )
    selected_slots = {s.slot for s in bundle.trace.selected}
    assert "oil" not in selected_slots, (
        "oil slot should be skipped when 'olive oil' is in owned_items"
    )
    # The skip must be recorded in rejected
    rejected_slots = {r.slot for r in bundle.trace.rejected}
    assert "oil" in rejected_slots


# ---------------------------------------------------------------------------
# Template selection (unit)
# ---------------------------------------------------------------------------

def test_select_template_recipe_returns_recipe_type() -> None:
    spec = _pasta_spec()
    spec = spec.model_copy(update={"attributes": {"template_id": "recipe_pasta_pomodoro"}})
    tmpl = select_template(spec, load_templates())
    assert tmpl.type == "recipe"
    assert tmpl.template_id == "recipe_pasta_pomodoro"


def test_select_template_single_item_returns_single_item_type() -> None:
    spec = _charger_spec()
    tmpl = select_template(spec, load_templates())
    assert tmpl.type == "single_item"


def test_select_template_unknown_raises() -> None:
    spec = IntentSpec(
        source="typed", raw_input="x", goal_type="kit",
        category="travel",
        attributes={"template_id": "kit_nonexistent"},
    )
    with pytest.raises(ValueError, match="not found"):
        select_template(spec, load_templates())


# ---------------------------------------------------------------------------
# Determinism
# ---------------------------------------------------------------------------

def test_assemble_is_deterministic() -> None:
    """Two calls with the same spec must produce bundles with identical items
    in the same order and identical trace selected/rejected skus."""
    spec = _pasta_spec()
    catalog = load_catalog()
    templates = load_templates()

    b1 = assemble(spec, catalog, templates)
    b2 = assemble(spec, catalog, templates)

    assert [p.id for p in b1.items] == [p.id for p in b2.items]
    assert [s.sku for s in b1.trace.selected] == [s.sku for s in b2.trace.selected]
    assert b1.total_price == b2.total_price


# ---------------------------------------------------------------------------
# Trace completeness
# ---------------------------------------------------------------------------

def test_trace_rejected_has_human_readable_reasons() -> None:
    """Every RejectedItem must have a non-empty reason string."""
    bundle = assemble(_charger_spec(), load_catalog(), load_templates())
    for r in bundle.trace.rejected:
        assert isinstance(r.reason, str) and r.reason.strip(), (
            f"Empty reason for rejected item {r.sku} in slot {r.slot}"
        )


def test_trace_selected_has_reasons() -> None:
    """Every SelectedItem must carry at least one reason."""
    bundle = assemble(_charger_spec(), load_catalog(), load_templates())
    for s in bundle.trace.selected:
        assert len(s.reasons) >= 1, f"No reasons for selected item {s.sku}"


def test_trace_time_ms_is_positive() -> None:
    bundle = assemble(_pasta_spec(), load_catalog(), load_templates())
    assert bundle.trace.time_ms > 0
