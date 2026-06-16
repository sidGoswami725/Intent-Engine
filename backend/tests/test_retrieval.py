"""tests/test_retrieval.py — unit tests for app.engine.retrieval.candidates_for_slot.

Verifies every hard filter in isolation and in combination, using the real seed
catalog.  All tests are deterministic (no randomness, no I/O beyond catalog load).
"""

from app.catalog.loader import load_catalog
from app.contracts import IntentSpec, Product
from app.contracts.models import CompatibilityTarget, Constraints, Slot
from app.engine.retrieval import RetrievalResult, candidates_for_slot


# ---------------------------------------------------------------------------
# Helpers / fixtures
# ---------------------------------------------------------------------------

def _charger_slot() -> Slot:
    return Slot(role="charger", subcategory="charger", required=True)


def _charger_spec(min_wattage: int = 96) -> IntentSpec:
    return IntentSpec(
        source="typed",
        raw_input="my MacBook charger broke",
        goal_type="replacement",
        category="electronics",
        constraints=Constraints(
            budget_total=80.0,
            compatibility_target=CompatibilityTarget(
                connector="USB-C",
                min_wattage=min_wattage,
            ),
        ),
    )


def _pasta_slot() -> Slot:
    return Slot(role="cheese", subcategory="cheese", required=False,
                dietary_substitutions={"vegan": "vegan_cheese"})


def _pasta_spec(dietary: list[str] | None = None) -> IntentSpec:
    return IntentSpec(
        source="typed",
        raw_input="pasta for 4 tonight",
        goal_type="recipe",
        category="grocery",
        constraints=Constraints(
            budget_total=30.0,
            dietary=dietary or [],
            servings=4,
        ),
    )


# ---------------------------------------------------------------------------
# Charger compatibility tests (INV-06)
# ---------------------------------------------------------------------------

def test_96w_charger_survives_hard_filters() -> None:
    """The 96W USB-C charger must pass all hard filters for a MacBook replacement."""
    result: RetrievalResult = candidates_for_slot(
        _charger_spec(), _charger_slot(), load_catalog()
    )
    sku_ids = {p.id for p in result.candidates}
    assert "sku_charger_96w_usbc" in sku_ids, (
        "96W charger should survive: connector matches + wattage >= 96W + in_stock"
    )


def test_60w_charger_is_excluded_due_to_wattage() -> None:
    """The 60W charger must be eliminated by the wattage hard filter (60 < 96)."""
    result = candidates_for_slot(_charger_spec(), _charger_slot(), load_catalog())
    sku_ids = {p.id for p in result.candidates}
    assert "sku_charger_60w_usbc" not in sku_ids, (
        "60W charger should be excluded: wattage 60 < required 96"
    )


def test_60w_charger_rejection_record_has_wattage_reason() -> None:
    """Rejection record for the 60W charger must mention wattage."""
    result = candidates_for_slot(_charger_spec(), _charger_slot(), load_catalog())
    bad_charger_rejections = [
        r for r in result.rejections if r.sku == "sku_charger_60w_usbc"
    ]
    assert bad_charger_rejections, "No rejection record for 60W charger"
    reason = bad_charger_rejections[0].reason.lower()
    assert "watt" in reason, f"Expected 'watt' in rejection reason, got: {reason!r}"


def test_140w_charger_survives_because_wattage_exceeds_minimum() -> None:
    """The 140W Apple charger also satisfies >= 96W — it must survive."""
    result = candidates_for_slot(_charger_spec(), _charger_slot(), load_catalog())
    sku_ids = {p.id for p in result.candidates}
    assert "sku_charger_140w_usbc" in sku_ids


def test_out_of_stock_charger_is_excluded() -> None:
    """The 45W out-of-stock charger must be excluded by both wattage and availability."""
    result = candidates_for_slot(_charger_spec(), _charger_slot(), load_catalog())
    sku_ids = {p.id for p in result.candidates}
    assert "sku_charger_45w_usbc_oos" not in sku_ids


# ---------------------------------------------------------------------------
# Dietary constraint tests
# ---------------------------------------------------------------------------

def test_vegetarian_cheese_excluded_by_vegan_dietary_flag() -> None:
    """Grana Padano has dietary_flags=["vegetarian"] only.
    With spec.constraints.dietary=["vegan"], it must be excluded because
    it does NOT carry the "vegan" flag."""
    # "vegan" diet → slot substitution routes to subcategory "vegan_cheese"
    # so the cheese slot now looks for vegan_cheese, not cheese.
    # To test the dietary-flag filter specifically, we use a plain cheese slot
    # with NO dietary_substitutions — forcing the filter (not substitution) to act.
    slot = Slot(role="cheese", subcategory="cheese", required=False,
                dietary_substitutions={})  # no substitution
    spec = _pasta_spec(dietary=["vegan"])
    result = candidates_for_slot(spec, slot, load_catalog())
    sku_ids = {p.id for p in result.candidates}
    # Grana Padano is only vegetarian, not vegan — must be excluded
    assert "sku_cheese_parmigiano_100g" not in sku_ids
    assert "sku_cheese_ricotta_250g" not in sku_ids


def test_vegan_cheese_survives_vegan_dietary_flag() -> None:
    """Violife vegan mozzarella has dietary_flags=["vegan","vegetarian"].
    But its subcategory is "vegan_cheese", so we need the substitution active."""
    # Using the slot with the dietary substitution — effective subcategory becomes vegan_cheese
    slot = _pasta_slot()
    spec = _pasta_spec(dietary=["vegan"])
    result = candidates_for_slot(spec, slot, load_catalog())
    sku_ids = {p.id for p in result.candidates}
    assert "sku_cheese_vegan_mozzarella_200g" in sku_ids, (
        "Vegan mozzarella must survive when vegan dietary flag is active"
    )


def test_no_dietary_constraint_keeps_all_in_stock_cheeses() -> None:
    """Without any dietary constraint, all in-stock cheeses in subcategory=cheese pass."""
    slot = Slot(role="cheese", subcategory="cheese", required=False,
                dietary_substitutions={})
    spec = _pasta_spec(dietary=[])
    result = candidates_for_slot(spec, slot, load_catalog())
    sku_ids = {p.id for p in result.candidates}
    # Both vegetarian-only cheeses should survive
    assert "sku_cheese_parmigiano_100g" in sku_ids
    assert "sku_cheese_ricotta_250g" in sku_ids


def test_vegetarian_constraint_excludes_nothing_in_cheese_subcategory() -> None:
    """All cheese items in the seed catalog are at least vegetarian,
    so a vegetarian constraint should not exclude any of them."""
    slot = Slot(role="cheese", subcategory="cheese", required=False,
                dietary_substitutions={})
    spec = _pasta_spec(dietary=["vegetarian"])
    result = candidates_for_slot(spec, slot, load_catalog())
    sku_ids = {p.id for p in result.candidates}
    assert "sku_cheese_parmigiano_100g" in sku_ids
    assert "sku_cheese_ricotta_250g" in sku_ids


# ---------------------------------------------------------------------------
# Category / subcategory isolation
# ---------------------------------------------------------------------------

def test_grocery_products_excluded_from_electronics_charger_slot() -> None:
    """Grocery items must never appear in an electronics charger slot."""
    result = candidates_for_slot(_charger_spec(), _charger_slot(), load_catalog())
    for product in result.candidates:
        assert product.category == "electronics", (
            f"Non-electronics product {product.id} leaked into charger results"
        )


def test_electronics_products_excluded_from_pasta_slot() -> None:
    """Electronics items must never appear in a grocery pasta slot."""
    slot = Slot(role="pasta", subcategory="pasta", required=True)
    result = candidates_for_slot(_pasta_spec(), slot, load_catalog())
    for product in result.candidates:
        assert product.category == "grocery", (
            f"Non-grocery product {product.id} leaked into pasta results"
        )


# ---------------------------------------------------------------------------
# Determinism assertion (INV-06)
# ---------------------------------------------------------------------------

def test_retrieval_is_deterministic() -> None:
    """Same inputs must always produce identical outputs (order-stable)."""
    catalog = load_catalog()
    spec = _charger_spec()
    slot = _charger_slot()

    result_a = candidates_for_slot(spec, slot, catalog)
    result_b = candidates_for_slot(spec, slot, catalog)

    assert [p.id for p in result_a.candidates] == [p.id for p in result_b.candidates]
    assert [(r.sku, r.reason) for r in result_a.rejections] == \
           [(r.sku, r.reason) for r in result_b.rejections]


# ---------------------------------------------------------------------------
# Rejection coverage: every eliminated product appears in rejections
# ---------------------------------------------------------------------------

def test_all_non_candidates_appear_in_rejections() -> None:
    """Every catalog product that is NOT a candidate must have a rejection record."""
    catalog = load_catalog()
    spec = _charger_spec()
    slot = _charger_slot()
    result = candidates_for_slot(spec, slot, catalog)

    candidate_ids = {p.id for p in result.candidates}
    rejected_ids = {r.sku for r in result.rejections}

    for product in catalog:
        if product.id not in candidate_ids:
            assert product.id in rejected_ids, (
                f"Product {product.id} is neither a candidate nor in rejections"
            )
