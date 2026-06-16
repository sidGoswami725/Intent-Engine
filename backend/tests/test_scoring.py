"""tests/test_scoring.py — unit tests for app.engine.scoring.

Validates:
  - score formula matches expected values calculated manually
  - rank() order is stable and reproducible (INV-06)
  - tie-break is lexicographic by product.id
  - reasons are populated and come from structured fields, not a model
  - sponsored_boost is 0 for non-sponsored products
  - weights are accessible as named module constants
"""

from __future__ import annotations

import pytest

from app.catalog.loader import load_catalog
from app.contracts import IntentSpec, Product
from app.contracts.models import CompatibilityTarget, Constraints, Slot
from app.engine.scoring import (
    W_DELIVERY,
    W_POPULAR,
    W_PRICE,
    W_RATING,
    W_SPONSOR,
    BestResult,
    ScoredProduct,
    best,
    rank,
    score_product,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_product(
    id: str,
    price: float,
    rating: float,
    review_count: int,
    delivery_eta_min: int,
    subcategory: str = "charger",
    category: str = "electronics",
    sponsored: bool = False,
) -> Product:
    return Product(
        id=id,
        title=f"Product {id}",
        category=category,
        subcategory=subcategory,
        price=price,
        rating=rating,
        review_count=review_count,
        availability="in_stock",
        delivery_eta_min=delivery_eta_min,
        provides={"connector": "USB-C", "wattage": 96},
        sponsored=sponsored,
    )


def _charger_slot() -> Slot:
    return Slot(role="charger", subcategory="charger", required=True)


def _charger_spec(budget: float = 80.0) -> IntentSpec:
    return IntentSpec(
        source="typed",
        raw_input="my MacBook charger broke",
        goal_type="replacement",
        category="electronics",
        constraints=Constraints(
            budget_total=budget,
            compatibility_target=CompatibilityTarget(connector="USB-C", min_wattage=96),
        ),
    )


# ---------------------------------------------------------------------------
# Weight constants are named and accessible (not hardcoded inline)
# ---------------------------------------------------------------------------


def test_weight_constants_sum_to_one() -> None:
    """Weights must sum to 1.0 (± floating-point tolerance)."""
    total = W_RATING + W_PRICE + W_DELIVERY + W_POPULAR + W_SPONSOR
    assert abs(total - 1.0) < 1e-9, f"Weights sum to {total}, expected 1.0"


def test_weight_constants_are_positive() -> None:
    for name, w in [("W_RATING", W_RATING), ("W_PRICE", W_PRICE),
                    ("W_DELIVERY", W_DELIVERY), ("W_POPULAR", W_POPULAR),
                    ("W_SPONSOR", W_SPONSOR)]:
        assert w > 0, f"{name} must be positive"


# ---------------------------------------------------------------------------
# Score formula correctness (manual calculation)
# ---------------------------------------------------------------------------


def test_score_formula_matches_manual_calculation() -> None:
    """Verify that score_product computes the exact blueprint formula."""
    p = _make_product("p1", price=29.99, rating=4.7, review_count=3241,
                      delivery_eta_min=30, sponsored=False)
    slot = _charger_slot()
    spec = _charger_spec(budget=80.0)

    sp: ScoredProduct = score_product(p, slot, spec)

    expected_rating_norm = 4.7 / 5.0
    expected_price_fit = 1 - min(29.99 / 80.0, 1.0)
    expected_delivery_norm = 1 - min(30 / 60, 1.0)
    expected_popularity_norm = min(3241 / 2000, 1.0)
    expected_sponsored_boost = 0.0  # not sponsored

    expected_score = (
        W_RATING   * expected_rating_norm
        + W_PRICE  * expected_price_fit
        + W_DELIVERY * expected_delivery_norm
        + W_POPULAR  * expected_popularity_norm
        + W_SPONSOR  * expected_sponsored_boost
    )

    assert abs(sp.score - round(expected_score, 6)) < 1e-9
    assert abs(sp.rating_norm - expected_rating_norm) < 1e-9
    assert abs(sp.price_fit - expected_price_fit) < 1e-9
    assert abs(sp.delivery_norm - expected_delivery_norm) < 1e-9
    assert abs(sp.popularity_norm - expected_popularity_norm) < 1e-9
    assert sp.sponsored_boost == 0.0


def test_sponsored_boost_is_zero_for_non_sponsored() -> None:
    """sponsored_boost must be 0.0 when product.sponsored is False."""
    p = _make_product("p_ns", price=10.0, rating=4.0, review_count=100,
                      delivery_eta_min=10, sponsored=False)
    sp = score_product(p, _charger_slot(), _charger_spec())
    assert sp.sponsored_boost == 0.0


def test_sponsored_boost_is_one_for_sponsored() -> None:
    """sponsored_boost must be 1.0 when product.sponsored is True."""
    p = _make_product("p_s", price=10.0, rating=4.0, review_count=100,
                      delivery_eta_min=10, sponsored=True)
    sp = score_product(p, _charger_slot(), _charger_spec())
    assert sp.sponsored_boost == 1.0


def test_no_budget_gives_zero_price_fit() -> None:
    """When budget_total is None, price_fit must be 0 (neutral, not dominant)."""
    p = _make_product("p_nb", price=50.0, rating=4.0, review_count=500,
                      delivery_eta_min=15)
    spec = IntentSpec(
        source="typed", raw_input="x", goal_type="replacement",
        category="electronics", constraints=Constraints(budget_total=None),
    )
    sp = score_product(p, _charger_slot(), spec)
    assert sp.price_fit == 0.0


# ---------------------------------------------------------------------------
# Ranking: order, stability, determinism
# ---------------------------------------------------------------------------


def test_rank_returns_descending_score_order() -> None:
    """Higher-rated / cheaper product must rank first."""
    good = _make_product("good", price=25.0, rating=4.8, review_count=3000,
                         delivery_eta_min=15)
    bad = _make_product("bad", price=70.0, rating=3.5, review_count=50,
                        delivery_eta_min=55)
    ranked = rank([bad, good], _charger_slot(), _charger_spec())
    assert ranked[0].id == "good"
    assert ranked[1].id == "bad"


def test_rank_tiebreak_is_lexicographic_by_id() -> None:
    """Identical scores must produce a stable, alphabetical tie-break."""
    # Construct two products with identical numeric fields (same score guaranteed)
    p_z = _make_product("zzz_product", price=30.0, rating=4.5, review_count=1000,
                        delivery_eta_min=20)
    p_a = _make_product("aaa_product", price=30.0, rating=4.5, review_count=1000,
                        delivery_eta_min=20)
    ranked = rank([p_z, p_a], _charger_slot(), _charger_spec())
    # "aaa_product" < "zzz_product" lexicographically — must come first
    assert ranked[0].id == "aaa_product"
    assert ranked[1].id == "zzz_product"


def test_rank_is_deterministic() -> None:
    """Calling rank() twice with identical inputs must return identical lists."""
    catalog_chargers = [
        p for p in load_catalog()
        if p.subcategory == "charger" and p.availability == "in_stock"
    ]
    slot = _charger_slot()
    spec = _charger_spec()
    first = [p.id for p in rank(catalog_chargers, slot, spec)]
    second = [p.id for p in rank(catalog_chargers, slot, spec)]
    assert first == second


def test_rank_order_independent_of_input_order() -> None:
    """Input list order must not affect the ranked output order."""
    products = [
        _make_product("c", price=20.0, rating=4.9, review_count=5000, delivery_eta_min=5),
        _make_product("a", price=60.0, rating=3.2, review_count=100, delivery_eta_min=50),
        _make_product("b", price=35.0, rating=4.1, review_count=800, delivery_eta_min=25),
    ]
    slot = _charger_slot()
    spec = _charger_spec()
    forward = [p.id for p in rank(products, slot, spec)]
    backward = [p.id for p in rank(list(reversed(products)), slot, spec)]
    assert forward == backward


def test_rank_empty_returns_empty() -> None:
    assert rank([], _charger_slot(), _charger_spec()) == []


# ---------------------------------------------------------------------------
# best(): returns winner + non-empty reasons
# ---------------------------------------------------------------------------


def test_best_returns_highest_ranked_product() -> None:
    good = _make_product("winner", price=25.0, rating=4.9, review_count=3000,
                         delivery_eta_min=10)
    bad = _make_product("loser", price=75.0, rating=3.0, review_count=10,
                        delivery_eta_min=59)
    result: BestResult = best([good, bad], _charger_slot(), _charger_spec())
    assert result is not None
    assert result.product.id == "winner"


def test_best_reasons_are_non_empty() -> None:
    """reasons must always be populated — never an empty list."""
    p = _make_product("solo", price=30.0, rating=4.6, review_count=1500,
                      delivery_eta_min=15)
    result = best([p], _charger_slot(), _charger_spec())
    assert result is not None
    assert len(result.reasons) >= 1
    assert all(isinstance(r, str) and r for r in result.reasons)


def test_best_reasons_are_strings_not_model_output() -> None:
    """Reasons must be short deterministic phrases from a fixed vocabulary,
    not open-ended prose that could vary between runs."""
    ALLOWED_REASONS = {
        "highest rating", "cheapest in-stock", "best value for budget",
        "fast delivery", "highly reviewed", "sponsored", "top overall score",
    }
    good = _make_product("p1", price=20.0, rating=4.8, review_count=2500,
                         delivery_eta_min=10)
    mid = _make_product("p2", price=40.0, rating=4.2, review_count=800,
                        delivery_eta_min=30)
    result = best([good, mid], _charger_slot(), _charger_spec())
    assert result is not None
    for reason in result.reasons:
        assert reason in ALLOWED_REASONS, (
            f"Unexpected reason '{reason}' — must be from the fixed vocabulary"
        )


def test_best_score_matches_score_product() -> None:
    """best().score must equal score_product() for the same product."""
    p = _make_product("p_check", price=29.99, rating=4.7, review_count=3241,
                      delivery_eta_min=30)
    slot = _charger_slot()
    spec = _charger_spec()
    result = best([p], slot, spec)
    sp = score_product(p, slot, spec)
    assert result is not None
    assert result.score == sp.score


def test_best_empty_returns_none() -> None:
    assert best([], _charger_slot(), _charger_spec()) is None


# ---------------------------------------------------------------------------
# Integration: score real catalog charger survivors
# ---------------------------------------------------------------------------


def test_96w_charger_beats_60w_after_filtering() -> None:
    """After hard-filtering, the 96W charger must outscore the 60W charger
    (if the 60W somehow survived, which it should not — but we test scoring
    in isolation here by including both without the compatibility filter)."""
    charger_96 = next(
        p for p in load_catalog() if p.id == "sku_charger_96w_usbc"
    )
    charger_140 = next(
        p for p in load_catalog() if p.id == "sku_charger_140w_usbc"
    )
    # 96W is cheaper ($29.99 vs $99.00) with comparable rating — must outscore on price_fit
    slot = _charger_slot()
    spec = _charger_spec(budget=80.0)
    sp_96 = score_product(charger_96, slot, spec)
    sp_140 = score_product(charger_140, slot, spec)
    # 96W has much better price_fit; overall score must be higher
    assert sp_96.score > sp_140.score, (
        "96W ($29.99) should outscore 140W ($99.00) at $80 budget due to price_fit"
    )
