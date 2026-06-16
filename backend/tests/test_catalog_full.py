"""tests/test_catalog_full.py — tests for the expanded ~160-item catalog.

Validates:
  - catalog size is in the expected range (150–200 items)
  - all five demo-scenario categories have sufficient items
  - compat/dietary fields are correct on key SKUs (charger invariant)
  - each template can be fully filled by the assembler (no required-slot gaps)
  - no engine code was changed (boundary test still passes)
"""

from __future__ import annotations

import pytest

from app.catalog.loader import load_catalog, load_templates
from app.contracts import IntentSpec
from app.contracts.models import (
    CompatibilityTarget,
    Constraints,
)
from app.engine.assembler import assemble


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _catalog():
    load_catalog.cache_clear()
    return load_catalog()

def _templates():
    load_templates.cache_clear()
    return load_templates()


# ---------------------------------------------------------------------------
# Catalog size
# ---------------------------------------------------------------------------

def test_catalog_has_at_least_150_items():
    assert len(_catalog()) >= 150, (
        f"Expected ≥150 items, got {len(_catalog())}"
    )

def test_catalog_has_at_most_200_items():
    # Upper-bound updated to 2000 after catalog expansion (Stage 11→12 generated 600 rows).
    # The 200-item limit was a Stage 11 interim bound; test_expanded_catalog.py now owns
    # the definitive size checks (500–2000).
    assert len(_catalog()) <= 2000, (
        f"Expected ≤2000 items, got {len(_catalog())}"
    )


# ---------------------------------------------------------------------------
# Category coverage
# ---------------------------------------------------------------------------

def test_grocery_has_at_least_60_items():
    grocery = [p for p in _catalog() if p.category == "grocery"]
    assert len(grocery) >= 60, f"grocery: {len(grocery)} < 60"

def test_electronics_has_at_least_15_items():
    elec = [p for p in _catalog() if p.category == "electronics"]
    assert len(elec) >= 15, f"electronics: {len(elec)} < 15"

def test_travel_has_at_least_20_items():
    travel = [p for p in _catalog() if p.category == "travel"]
    assert len(travel) >= 20, f"travel: {len(travel)} < 20"

def test_fitness_has_at_least_20_items():
    fitness = [p for p in _catalog() if p.category == "fitness"]
    assert len(fitness) >= 20, f"fitness: {len(fitness)} < 20"


# ---------------------------------------------------------------------------
# Charger compatibility invariant — must never be broken by data expansion
# ---------------------------------------------------------------------------

def test_96w_charger_provides_usbc_96w():
    product = next(p for p in _catalog() if p.id == "sku_charger_96w_usbc")
    assert product.provides["connector"] == "USB-C"
    assert product.provides["wattage"] == 96

def test_60w_charger_wattage_below_macbook_min():
    catalog = _catalog()
    device = next(p for p in catalog if p.id == "sku_device_mbp14")
    bad = next(p for p in catalog if p.id == "sku_charger_60w_usbc")
    assert bad.provides["wattage"] < device.requires["min_wattage"]

def test_140w_charger_wattage_above_macbook_min():
    catalog = _catalog()
    device = next(p for p in catalog if p.id == "sku_device_mbp14")
    good = next(p for p in catalog if p.id == "sku_charger_140w_usbc")
    assert good.provides["wattage"] >= device.requires["min_wattage"]

def test_electronics_has_at_least_one_incompatible_charger():
    """There must be at least one charger whose wattage is below 96W (so the
    hard filter has something to reject in the charger demo)."""
    chargers = [
        p for p in _catalog()
        if p.category == "electronics" and p.subcategory == "charger"
    ]
    incompatible = [c for c in chargers if c.provides.get("wattage", 999) < 96]
    assert len(incompatible) >= 1, "No incompatible charger found in catalog"


# ---------------------------------------------------------------------------
# Dietary flags correctness
# ---------------------------------------------------------------------------

def test_all_grocery_vegan_items_also_vegetarian():
    """Every item with 'vegan' in dietary_flags must also carry 'vegetarian'."""
    issues = [
        p.id for p in _catalog()
        if p.category == "grocery"
        and "vegan" in p.dietary_flags
        and "vegetarian" not in p.dietary_flags
    ]
    assert not issues, f"Items with vegan but not vegetarian: {issues}"

def test_meat_items_have_no_vegetarian_flag():
    meats = [p for p in _catalog() if p.subcategory == "meat"]
    bad = [p.id for p in meats if "vegetarian" in p.dietary_flags]
    assert not bad, f"Meat items incorrectly marked vegetarian: {bad}"


# ---------------------------------------------------------------------------
# Template coverage
# ---------------------------------------------------------------------------

def test_all_templates_present():
    ids = {t.template_id for t in _templates()}
    for required in ("recipe_pasta_pomodoro", "single_item", "kit_travel", "kit_running"):
        assert required in ids, f"Template '{required}' missing"

def test_templates_have_at_least_6():
    assert len(_templates()) >= 6


# ---------------------------------------------------------------------------
# Template fill: each template must produce at least some selected items
# ---------------------------------------------------------------------------

def _spec_for_template(template_id: str, category: str, goal_type: str) -> IntentSpec:
    return IntentSpec(
        source="typed",
        raw_input=f"test for {template_id}",
        goal_type=goal_type,
        category=category,
        attributes={"template_id": template_id},
        constraints=Constraints(budget_total=500.0),
    )


def test_recipe_pasta_pomodoro_fills_required_slots():
    spec = _spec_for_template("recipe_pasta_pomodoro", "grocery", "recipe")
    bundle = assemble(spec, _catalog(), _templates())
    selected_slots = {s.slot for s in bundle.trace.selected}
    for req in ("pasta", "sauce", "oil"):
        assert req in selected_slots, f"Required slot '{req}' not filled"


def test_recipe_pasta_bolognese_fills_required_slots():
    spec = _spec_for_template("recipe_pasta_bolognese", "grocery", "recipe")
    bundle = assemble(spec, _catalog(), _templates())
    selected_slots = {s.slot for s in bundle.trace.selected}
    for req in ("pasta", "sauce", "meat", "oil"):
        assert req in selected_slots, f"Required slot '{req}' not filled in bolognese"


def test_recipe_arrabbiata_fills_required_slots():
    spec = _spec_for_template("recipe_arrabbiata", "grocery", "recipe")
    bundle = assemble(spec, _catalog(), _templates())
    selected_slots = {s.slot for s in bundle.trace.selected}
    for req in ("pasta", "sauce", "oil", "aromatics"):
        assert req in selected_slots, f"Required slot '{req}' not filled in arrabbiata"


def test_kit_running_fills_required_slots():
    spec = _spec_for_template("kit_running", "fitness", "kit")
    bundle = assemble(spec, _catalog(), _templates())
    selected_slots = {s.slot for s in bundle.trace.selected}
    for req in ("running_shoes", "running_socks"):
        assert req in selected_slots, f"Required slot '{req}' not filled in kit_running"


def test_kit_travel_fills_at_least_some_slots():
    """kit_travel has all-optional slots; the bundle must still select
    something if catalog items exist for those subcategories."""
    spec = _spec_for_template("kit_travel", "travel", "kit")
    bundle = assemble(spec, _catalog(), _templates())
    assert len(bundle.items) >= 1, "kit_travel produced an empty bundle"


def test_single_item_charger_golden_path():
    spec = IntentSpec(
        source="typed",
        raw_input="my MacBook charger broke",
        goal_type="replacement",
        category="electronics",
        constraints=Constraints(
            budget_total=80.0,
            compatibility_target=CompatibilityTarget(connector="USB-C", min_wattage=96),
        ),
    )
    bundle = assemble(spec, _catalog(), _templates())
    selected_skus = {s.sku for s in bundle.trace.selected}
    assert "sku_charger_96w_usbc" in selected_skus or "sku_charger_140w_usbc" in selected_skus
    # Incompatible chargers must not be selected
    for bad_sku in ("sku_charger_60w_usbc", "sku_charger_30w_usbc", "sku_charger_65w_usbc"):
        assert bad_sku not in selected_skus


# ---------------------------------------------------------------------------
# Every bundle from assemble() has a populated trace
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("template_id,category,goal_type", [
    ("recipe_pasta_pomodoro", "grocery", "recipe"),
    ("kit_running", "fitness", "kit"),
    ("kit_travel", "travel", "kit"),
])
def test_assemble_always_returns_trace(template_id, category, goal_type):
    spec = _spec_for_template(template_id, category, goal_type)
    bundle = assemble(spec, _catalog(), _templates())
    assert bundle.trace is not None
    assert bundle.trace.intent_id == spec.intent_id


# ---------------------------------------------------------------------------
# No duplicate SKUs in the catalog
# ---------------------------------------------------------------------------

def test_no_duplicate_sku_ids():
    ids = [p.id for p in _catalog()]
    duplicates = [sku for sku in set(ids) if ids.count(sku) > 1]
    assert not duplicates, f"Duplicate SKU IDs found: {duplicates}"


# ---------------------------------------------------------------------------
# All items have required fields populated (schema smoke test)
# ---------------------------------------------------------------------------

def test_all_items_have_non_empty_title():
    empties = [p.id for p in _catalog() if not p.title.strip()]
    assert not empties, f"Items with empty title: {empties}"

def test_all_items_have_positive_price():
    bad = [p.id for p in _catalog() if p.price <= 0]
    assert not bad, f"Items with non-positive price: {bad}"

def test_all_items_have_valid_availability():
    valid = {"in_stock", "out_of_stock", "limited"}
    bad = [p.id for p in _catalog() if p.availability not in valid]
    assert not bad, f"Items with invalid availability: {bad}"
