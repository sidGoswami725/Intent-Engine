"""tests/test_profile_p2.py — Prompt 12 (P2) test suite for PreferenceProfile derivation.

Tests
-----
1.  user_c (empty history) → neutral profile
2.  user_a (premium history) → Apple/Logitech top brand affinity, high price/rating ranges
3.  user_b (budget history) → budget brands top, low price range
4.  Affinity weights sum to 1.0 for user_a and user_b
5.  Determinism: same history → identical profile (called twice)
6.  Order-independence: shuffled history → identical profile
7.  price_range.preferred and rating_range.preferred are within [min, max]
8.  avg_spend is the mean per-item price (exact value check for a hand-crafted fixture)
9.  Single-item history produces min == max == preferred for both ranges
10. brand=None items are excluded from brand_affinity but counted for category/subcategory
11. Boundary: app.engine.profile imports neither app.ai nor app.identity (AST check)
12. PreferenceProfile, PriceRange, RatingRange importable from app.contracts
"""

from __future__ import annotations

import ast
import copy
import json
import random
from pathlib import Path
from statistics import median

import pytest

from app.contracts.models import Order, OrderItem, PreferenceProfile, PriceRange, RatingRange
from app.engine.profile import derive_profile

# ---------------------------------------------------------------------------
# Fixtures — load the seeded personas
# ---------------------------------------------------------------------------

_ORDERS_PATH = (
    Path(__file__).parent.parent / "app" / "identity" / "seed_orders.json"
)


def _load_orders_for(user_id: str) -> list[Order]:
    raw: list[dict] = json.loads(_ORDERS_PATH.read_text(encoding="utf-8"))
    return [Order.model_validate(o) for o in raw if o["user_id"] == user_id]


@pytest.fixture(scope="module")
def orders_a() -> list[Order]:
    return _load_orders_for("user_a")


@pytest.fixture(scope="module")
def orders_b() -> list[Order]:
    return _load_orders_for("user_b")


@pytest.fixture(scope="module")
def profile_a(orders_a: list[Order]) -> PreferenceProfile:
    return derive_profile(orders_a)


@pytest.fixture(scope="module")
def profile_b(orders_b: list[Order]) -> PreferenceProfile:
    return derive_profile(orders_b)


# ---------------------------------------------------------------------------
# 1. Neutral profile (user_c — no orders)
# ---------------------------------------------------------------------------


def test_empty_history_is_neutral() -> None:
    profile = derive_profile([])
    assert profile.is_neutral is True
    assert profile.brand_affinity == {}
    assert profile.category_affinity == {}
    assert profile.subcategory_affinity == {}
    assert profile.price_range is None
    assert profile.avg_spend is None
    assert profile.rating_range is None


def test_orders_with_empty_items_list_is_neutral() -> None:
    """An order with an empty items list should still produce a neutral profile."""
    empty_order = Order(order_id="o1", user_id="user_c", timestamp="2026-01-01T00:00:00Z", items=[])
    profile = derive_profile([empty_order])
    assert profile.is_neutral is True


# ---------------------------------------------------------------------------
# 2. user_a — Apple/Logitech affinity, premium price/rating
# ---------------------------------------------------------------------------


def test_profile_a_not_neutral(profile_a: PreferenceProfile) -> None:
    assert profile_a.is_neutral is False


def test_profile_a_apple_top_brand(profile_a: PreferenceProfile) -> None:
    """Apple and Logitech should be the two highest-affinity brands for user_a.

    The seed data has: Logitech×4 items, Apple×3 items — so Logitech comes first
    by raw count, but Apple must still be in the top 2 and both must outrank
    every other brand.
    """
    assert "Apple" in profile_a.brand_affinity
    assert "Logitech" in profile_a.brand_affinity
    top_two = sorted(profile_a.brand_affinity, key=profile_a.brand_affinity.__getitem__, reverse=True)[:2]
    assert "Apple" in top_two, f"Expected Apple in top-2 brands, got {top_two}"
    assert "Logitech" in top_two, f"Expected Logitech in top-2 brands, got {top_two}"


def test_profile_a_logitech_in_top_brands(profile_a: PreferenceProfile) -> None:
    """Logitech must appear and have non-zero affinity."""
    assert "Logitech" in profile_a.brand_affinity
    assert profile_a.brand_affinity["Logitech"] > 0.0


def test_profile_a_electronics_category_present(profile_a: PreferenceProfile) -> None:
    assert "electronics" in profile_a.category_affinity
    assert profile_a.category_affinity["electronics"] > 0.0


def test_profile_a_high_price_range(profile_a: PreferenceProfile) -> None:
    """user_a buys premium items — median price should be well above $50."""
    assert profile_a.price_range is not None
    assert profile_a.price_range.preferred > 50.0


def test_profile_a_high_rating_range(profile_a: PreferenceProfile) -> None:
    """user_a consistently buys highly-rated items — min rating should be ≥ 3.5."""
    assert profile_a.rating_range is not None
    assert profile_a.rating_range.min >= 3.5


# ---------------------------------------------------------------------------
# 3. user_b — budget brands top, low price range
# ---------------------------------------------------------------------------


def test_profile_b_not_neutral(profile_b: PreferenceProfile) -> None:
    assert profile_b.is_neutral is False


def test_profile_b_budget_brands_present(profile_b: PreferenceProfile) -> None:
    """Budget brands like Generic, Anker, UGREEN should appear."""
    budget_brands = {"Generic", "Anker", "UGREEN", "Baseus", "Lamicall", "Belkin",
                     "AmazonBasics", "amFilm", "Inateck", "Sterilite"}
    found = budget_brands & set(profile_b.brand_affinity.keys())
    assert len(found) >= 3, f"Expected ≥3 budget brands, got: {found}"


def test_profile_b_low_price_range(profile_b: PreferenceProfile) -> None:
    """user_b buys cheap items — median price should be below $30."""
    assert profile_b.price_range is not None
    assert profile_b.price_range.preferred < 30.0


def test_profile_b_max_price_below_profile_a_preferred(
    profile_a: PreferenceProfile, profile_b: PreferenceProfile
) -> None:
    """user_b's maximum price should be well below user_a's preferred price."""
    assert profile_b.price_range is not None
    assert profile_a.price_range is not None
    assert profile_b.price_range.max < profile_a.price_range.preferred


# ---------------------------------------------------------------------------
# 4. Affinity weights sum to 1.0
# ---------------------------------------------------------------------------


def _approx_sum(d: dict[str, float]) -> float:
    return round(sum(d.values()), 6)


def test_brand_affinity_sums_to_one_a(profile_a: PreferenceProfile) -> None:
    assert _approx_sum(profile_a.brand_affinity) == pytest.approx(1.0, abs=1e-5)


def test_brand_affinity_sums_to_one_b(profile_b: PreferenceProfile) -> None:
    assert _approx_sum(profile_b.brand_affinity) == pytest.approx(1.0, abs=1e-5)


def test_category_affinity_sums_to_one_a(profile_a: PreferenceProfile) -> None:
    assert _approx_sum(profile_a.category_affinity) == pytest.approx(1.0, abs=1e-5)


def test_subcategory_affinity_sums_to_one_b(profile_b: PreferenceProfile) -> None:
    assert _approx_sum(profile_b.subcategory_affinity) == pytest.approx(1.0, abs=1e-5)


# ---------------------------------------------------------------------------
# 5. Determinism: same history → identical profile
# ---------------------------------------------------------------------------


def test_determinism_user_a(orders_a: list[Order]) -> None:
    p1 = derive_profile(orders_a)
    p2 = derive_profile(orders_a)
    assert p1.model_dump() == p2.model_dump()


def test_determinism_user_b(orders_b: list[Order]) -> None:
    p1 = derive_profile(orders_b)
    p2 = derive_profile(orders_b)
    assert p1.model_dump() == p2.model_dump()


# ---------------------------------------------------------------------------
# 6. Order-independence: shuffled input → identical profile
# ---------------------------------------------------------------------------


def test_order_independence_user_a(orders_a: list[Order]) -> None:
    shuffled = list(orders_a)
    random.seed(42)
    random.shuffle(shuffled)
    p_original = derive_profile(orders_a)
    p_shuffled = derive_profile(shuffled)
    assert p_original.model_dump() == p_shuffled.model_dump()


def test_order_independence_user_b(orders_b: list[Order]) -> None:
    shuffled = list(orders_b)
    random.seed(99)
    random.shuffle(shuffled)
    p_original = derive_profile(orders_b)
    p_shuffled = derive_profile(shuffled)
    assert p_original.model_dump() == p_shuffled.model_dump()


# ---------------------------------------------------------------------------
# 7. price_range.preferred and rating_range.preferred are within [min, max]
# ---------------------------------------------------------------------------


def test_price_preferred_in_range(profile_a: PreferenceProfile) -> None:
    pr = profile_a.price_range
    assert pr is not None
    assert pr.min <= pr.preferred <= pr.max


def test_rating_preferred_in_range(profile_a: PreferenceProfile) -> None:
    rr = profile_a.rating_range
    assert rr is not None
    assert rr.min <= rr.preferred <= rr.max


def test_price_preferred_in_range_b(profile_b: PreferenceProfile) -> None:
    pr = profile_b.price_range
    assert pr is not None
    assert pr.min <= pr.preferred <= pr.max


# ---------------------------------------------------------------------------
# 8. avg_spend exact check against a hand-crafted fixture
# ---------------------------------------------------------------------------


def _make_item(price: float, rating: float = 4.0, brand: str = "BrandX") -> OrderItem:
    return OrderItem(
        product_id="p1", title="T", brand=brand,
        category="electronics", subcategory="charger",
        price=price, rating=rating,
    )


def test_avg_spend_exact() -> None:
    """Verify avg_spend = mean per-item price for a known fixture."""
    items = [_make_item(10.0), _make_item(20.0), _make_item(30.0)]
    order = Order(order_id="o1", user_id="u1", timestamp="2026-01-01T00:00:00Z", items=items)
    profile = derive_profile([order])
    assert profile.avg_spend == pytest.approx(20.0, abs=1e-5)


def test_price_range_exact() -> None:
    """Verify price_range.min/max/preferred for a known fixture."""
    items = [_make_item(10.0), _make_item(20.0), _make_item(30.0)]
    order = Order(order_id="o1", user_id="u1", timestamp="2026-01-01T00:00:00Z", items=items)
    profile = derive_profile([order])
    assert profile.price_range is not None
    assert profile.price_range.min == pytest.approx(10.0)
    assert profile.price_range.max == pytest.approx(30.0)
    assert profile.price_range.preferred == pytest.approx(20.0)   # median of [10,20,30]


def test_rating_range_exact() -> None:
    """Verify rating_range.min/max/preferred for a known fixture."""
    items = [
        _make_item(10.0, rating=3.5),
        _make_item(20.0, rating=4.5),
        _make_item(30.0, rating=5.0),
    ]
    order = Order(order_id="o1", user_id="u1", timestamp="2026-01-01T00:00:00Z", items=items)
    profile = derive_profile([order])
    assert profile.rating_range is not None
    assert profile.rating_range.min == pytest.approx(3.5)
    assert profile.rating_range.max == pytest.approx(5.0)
    assert profile.rating_range.preferred == pytest.approx(4.5)   # median of [3.5,4.5,5.0]


# ---------------------------------------------------------------------------
# 9. Single-item history: min == max == preferred
# ---------------------------------------------------------------------------


def test_single_item_min_max_equal() -> None:
    items = [_make_item(49.99, rating=4.2)]
    order = Order(order_id="o1", user_id="u1", timestamp="2026-01-01T00:00:00Z", items=items)
    profile = derive_profile([order])
    assert profile.price_range is not None
    assert profile.price_range.min == profile.price_range.max == profile.price_range.preferred
    assert profile.rating_range is not None
    assert profile.rating_range.min == profile.rating_range.max == profile.rating_range.preferred
    assert profile.brand_affinity == {"BrandX": pytest.approx(1.0)}
    assert profile.avg_spend == pytest.approx(49.99, abs=1e-4)


# ---------------------------------------------------------------------------
# 10. brand=None items are excluded from brand_affinity, counted for others
# ---------------------------------------------------------------------------


def test_null_brand_excluded_from_brand_affinity() -> None:
    items = [
        OrderItem(product_id="p1", title="T", brand=None,
                  category="electronics", subcategory="charger", price=10.0, rating=4.0),
        OrderItem(product_id="p2", title="T2", brand="Apple",
                  category="electronics", subcategory="laptop", price=20.0, rating=4.5),
    ]
    order = Order(order_id="o1", user_id="u1", timestamp="2026-01-01T00:00:00Z", items=items)
    profile = derive_profile([order])
    # Only Apple in brand affinity (None brand skipped)
    assert list(profile.brand_affinity.keys()) == ["Apple"]
    assert profile.brand_affinity["Apple"] == pytest.approx(1.0)
    # Both items counted for category
    assert profile.category_affinity["electronics"] == pytest.approx(1.0)
    # Both subcategories counted
    assert "charger" in profile.subcategory_affinity
    assert "laptop" in profile.subcategory_affinity


# ---------------------------------------------------------------------------
# 11. Boundary: profile.py imports neither app.ai nor app.identity
# ---------------------------------------------------------------------------


_PROFILE_PATH = Path(__file__).parent.parent / "app" / "engine" / "profile.py"

_FORBIDDEN_BOUNDARY: tuple[str, ...] = ("app.ai", "app.identity")


def _collect_imports(source: str) -> list[str]:
    tree = ast.parse(source)
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                modules.append(node.module)
    return modules


def test_profile_boundary_no_ai_no_identity() -> None:
    source = _PROFILE_PATH.read_text(encoding="utf-8")
    imports = _collect_imports(source)
    violations = [
        m for m in imports
        if any(
            m == prefix or m.startswith(prefix + ".")
            for prefix in _FORBIDDEN_BOUNDARY
        )
    ]
    assert not violations, (
        "app/engine/profile.py must not import app.ai or app.identity.\n"
        "Violations: " + ", ".join(violations)
    )


# ---------------------------------------------------------------------------
# 12. PreferenceProfile, PriceRange, RatingRange importable from app.contracts
# ---------------------------------------------------------------------------


def test_contracts_exports() -> None:
    from app.contracts import PreferenceProfile as PP, PriceRange as PR, RatingRange as RR  # noqa
    assert PP is PreferenceProfile
    assert PR is PriceRange
    assert RR is RatingRange
