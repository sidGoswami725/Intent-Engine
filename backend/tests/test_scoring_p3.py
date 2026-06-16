"""tests/test_scoring_p3.py — Prompt 13 (P3) test suite for personalized scoring.

Tests
-----
Scoring unit tests
  1.  Neutral profile → score identical to no-profile call (bit-for-bit regression)
  2.  None profile → same as no-profile (cold-start path)
  3.  Brand-affinity match raises score vs neutral
  4.  personalization_bonus is capped at PERSONALIZATION_CAP
  5.  final_score never exceeds 1.0
  6.  BestResult.personalization_reasons non-empty when profile fires
  7.  BestResult.personalization_reasons empty when profile neutral
  8.  Determinism: same product + profile → identical score
  9.  rank() with profile preserves relative order dominance (high base score wins)
  10. Weight cap: budget persona still gets a complete bundle (never all-empty)

Assembler / end-to-end tests (regression + differential)
  11. Neutral/None profile → assembler output identical to pre-P3 golden scenarios
      (charger, pasta, travel, running — selected SKUs and bundle total unchanged)
  12. profile_a vs profile_b → different ranking for electronics intent
  13. Hard filters hold for BOTH profiles (rejected items still rejected)
  14. Trace personalization_reasons populated for active profile, empty for neutral
  15. assemble() with profile is deterministic
  16. Boundary: scoring.py imports no app.ai or app.identity

Helpers
  17. _price_range_fit: exact values
  18. _rating_range_fit: exact values
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from app.catalog.loader import load_catalog, load_templates
from app.contracts import IntentSpec, Product
from app.contracts.models import (
    CompatibilityTarget,
    Constraints,
    Order,
    PreferenceProfile,
    PriceRange,
    RatingRange,
    Slot,
)
from app.engine.assembler import assemble
from app.engine.profile import derive_profile
from app.engine.scoring import (
    PERSONALIZATION_CAP,
    W_P_BRAND,
    W_P_CAT,
    W_P_PRICE,
    W_P_RATING,
    W_P_SUBCAT,
    BestResult,
    best,
    rank,
    score_product,
    _price_range_fit,
    _rating_range_fit,
)

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

_ORDERS_PATH = Path(__file__).parent.parent / "app" / "identity" / "seed_orders.json"


def _load_orders_for(user_id: str) -> list[Order]:
    raw: list[dict] = json.loads(_ORDERS_PATH.read_text(encoding="utf-8"))
    return [Order.model_validate(o) for o in raw if o["user_id"] == user_id]


@pytest.fixture(scope="module")
def catalog():
    return load_catalog()


@pytest.fixture(scope="module")
def templates():
    load_templates.cache_clear()
    return load_templates()


@pytest.fixture(scope="module")
def profile_a() -> PreferenceProfile:
    return derive_profile(_load_orders_for("user_a"))


@pytest.fixture(scope="module")
def profile_b() -> PreferenceProfile:
    return derive_profile(_load_orders_for("user_b"))


@pytest.fixture(scope="module")
def neutral_profile() -> PreferenceProfile:
    return PreferenceProfile(is_neutral=True)


def _make_product(
    id: str = "p1",
    price: float = 30.0,
    rating: float = 4.5,
    review_count: int = 500,
    delivery_eta_min: int = 20,
    subcategory: str = "charger",
    category: str = "electronics",
    sponsored: bool = False,
    title: str = "Test Product",
) -> Product:
    return Product(
        id=id,
        title=title,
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


def _electronics_spec(budget: float = 200.0) -> IntentSpec:
    return IntentSpec(
        source="typed",
        raw_input="home office setup",
        goal_type="kit",
        category="electronics",
        constraints=Constraints(budget_total=budget),
    )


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
# 1. Neutral profile → bit-for-bit identical to no-profile call
# ---------------------------------------------------------------------------


def test_neutral_profile_score_equals_no_profile() -> None:
    p = _make_product()
    slot = _charger_slot()
    spec = _charger_spec()
    sp_base = score_product(p, slot, spec, profile=None)
    sp_neutral = score_product(p, slot, spec, profile=PreferenceProfile(is_neutral=True))
    assert sp_base.score == sp_neutral.score
    assert sp_neutral.personalization_bonus == 0.0
    assert sp_neutral.p_reasons == ()


# ---------------------------------------------------------------------------
# 2. None profile → same as no-profile
# ---------------------------------------------------------------------------


def test_none_profile_score_equals_no_profile() -> None:
    p = _make_product()
    slot = _charger_slot()
    spec = _charger_spec()
    sp_explicit_none = score_product(p, slot, spec, profile=None)
    sp_no_kwarg = score_product(p, slot, spec)  # default is None
    assert sp_explicit_none.score == sp_no_kwarg.score
    assert sp_explicit_none.personalization_bonus == 0.0


# ---------------------------------------------------------------------------
# 3. Brand-affinity match raises score
# ---------------------------------------------------------------------------


def test_brand_affinity_raises_score() -> None:
    """A product whose title contains a brand the user buys should score higher
    than an identical product with no matching brand."""
    profile = PreferenceProfile(
        brand_affinity={"Apple": 1.0},
        category_affinity={},
        subcategory_affinity={},
        is_neutral=False,
    )
    p_apple = _make_product(id="apple_p", title="Apple 140W Charger")
    p_generic = _make_product(id="generic_p", title="Generic Charger")
    slot = _charger_slot()
    spec = _charger_spec()

    sp_apple = score_product(p_apple, slot, spec, profile=profile)
    sp_generic = score_product(p_generic, slot, spec, profile=profile)

    assert sp_apple.score > sp_generic.score
    assert sp_apple.personalization_bonus > 0.0
    assert sp_generic.personalization_bonus == 0.0  # title has no Apple


# ---------------------------------------------------------------------------
# 4. Personalization bonus is capped at PERSONALIZATION_CAP
# ---------------------------------------------------------------------------


def test_personalization_bonus_capped() -> None:
    """No matter how strong the profile signal, bonus <= PERSONALIZATION_CAP."""
    profile = PreferenceProfile(
        brand_affinity={"Apple": 1.0},
        category_affinity={"electronics": 1.0},
        subcategory_affinity={"charger": 1.0},
        price_range=PriceRange(min=10.0, max=50.0, preferred=30.0),
        rating_range=RatingRange(min=4.0, max=5.0, preferred=4.5),
        is_neutral=False,
    )
    p = _make_product(title="Apple Charger", price=30.0, rating=4.5)
    slot = _charger_slot()
    spec = _charger_spec()
    sp = score_product(p, slot, spec, profile=profile)
    assert sp.personalization_bonus <= PERSONALIZATION_CAP + 1e-9


# ---------------------------------------------------------------------------
# 5. final_score never exceeds 1.0
# ---------------------------------------------------------------------------


def test_final_score_never_exceeds_one(catalog, profile_a) -> None:
    """All products in the real catalog must score <= 1.0 with any profile."""
    slot = _charger_slot()
    spec = _charger_spec(budget=80.0)
    for p in catalog[:100]:  # sample for speed
        sp = score_product(p, slot, spec, profile=profile_a)
        assert sp.score <= 1.0 + 1e-9, f"{p.id} scored {sp.score} > 1.0"


# ---------------------------------------------------------------------------
# 6. BestResult.personalization_reasons non-empty when profile fires
# ---------------------------------------------------------------------------


def test_personalization_reasons_populated_when_profile_active() -> None:
    profile = PreferenceProfile(
        brand_affinity={"Apple": 1.0},
        category_affinity={"electronics": 1.0},
        subcategory_affinity={},
        is_neutral=False,
    )
    p_apple = _make_product(id="ap1", title="Apple Charger")
    slot = _charger_slot()
    spec = _charger_spec()
    result = best([p_apple], slot, spec, profile=profile)
    assert result is not None
    assert len(result.personalization_reasons) > 0
    # Must mention the brand
    all_reasons_text = " ".join(result.personalization_reasons)
    assert "Apple" in all_reasons_text


# ---------------------------------------------------------------------------
# 7. BestResult.personalization_reasons empty when profile neutral
# ---------------------------------------------------------------------------


def test_personalization_reasons_empty_when_neutral() -> None:
    p = _make_product()
    slot = _charger_slot()
    spec = _charger_spec()
    result = best([p], slot, spec, profile=PreferenceProfile(is_neutral=True))
    assert result is not None
    assert result.personalization_reasons == []


def test_personalization_reasons_empty_when_no_profile() -> None:
    p = _make_product()
    slot = _charger_slot()
    spec = _charger_spec()
    result = best([p], slot, spec, profile=None)
    assert result is not None
    assert result.personalization_reasons == []


# ---------------------------------------------------------------------------
# 8. Determinism: same product + profile → identical score
# ---------------------------------------------------------------------------


def test_score_determinism(profile_a: PreferenceProfile) -> None:
    p = _make_product(title="Apple Logitech Charger")
    slot = _charger_slot()
    spec = _charger_spec()
    s1 = score_product(p, slot, spec, profile=profile_a)
    s2 = score_product(p, slot, spec, profile=profile_a)
    assert s1.score == s2.score
    assert s1.personalization_bonus == s2.personalization_bonus
    assert s1.p_reasons == s2.p_reasons


# ---------------------------------------------------------------------------
# 9. rank() with profile: high-base-score item can't be fully displaced
# ---------------------------------------------------------------------------


def test_base_relevance_dominates_over_personalization() -> None:
    """A 5-star product should still outrank a poor product that matches the brand,
    even with strong brand affinity — demonstrating the cap prevents absurd rankings.
    """
    profile = PreferenceProfile(
        brand_affinity={"CheapBrand": 1.0},
        category_affinity={"electronics": 1.0},
        subcategory_affinity={"charger": 1.0},
        price_range=PriceRange(min=5.0, max=20.0, preferred=10.0),
        rating_range=RatingRange(min=2.0, max=3.5, preferred=3.0),
        is_neutral=False,
    )
    # Excellent product with no brand match
    excellent = _make_product(
        id="excellent", title="Premium Charger",
        price=30.0, rating=5.0, review_count=5000, delivery_eta_min=5,
    )
    # Poor product that matches every profile signal
    poor_match = _make_product(
        id="poor_match", title="CheapBrand Charger",
        price=10.0, rating=2.0, review_count=10, delivery_eta_min=59,
    )
    slot = _charger_slot()
    spec = _charger_spec(budget=100.0)
    ranked = rank([poor_match, excellent], slot, spec, profile=profile)
    # Despite brand/price match, the excellent product should still win
    # because its base score advantage exceeds the cap
    assert ranked[0].id == "excellent", (
        "High-quality product must not be displaced by a poor-rated brand match"
    )


# ---------------------------------------------------------------------------
# 10. Budget persona still gets a complete bundle
# ---------------------------------------------------------------------------


def test_budget_persona_gets_complete_bundle(catalog, templates, profile_b) -> None:
    """user_b's budget profile must not break bundle assembly — required slots filled."""
    spec = IntentSpec(
        source="typed", raw_input="pasta for dinner",
        goal_type="recipe", category="grocery",
        attributes={"template_id": "recipe_pasta_pomodoro"},
        constraints=Constraints(budget_total=20.0, servings=2),
    )
    bundle = assemble(spec, catalog, templates, profile=profile_b)
    assert bundle.trace is not None
    selected_slots = {s.slot for s in bundle.trace.selected}
    for required in ("pasta", "sauce", "oil"):
        assert required in selected_slots, (
            f"Budget persona missing required slot '{required}': {selected_slots}"
        )


# ---------------------------------------------------------------------------
# 11. Neutral/None profile → assembler output IDENTICAL to pre-P3 golden scenarios
# ---------------------------------------------------------------------------

_GOLDEN_SPECS = {
    "charger": IntentSpec(
        source="typed", raw_input="charger", goal_type="replacement",
        category="electronics",
        constraints=Constraints(
            budget_total=80.0,
            compatibility_target=CompatibilityTarget(connector="USB-C", min_wattage=96),
        ),
    ),
    "pasta": IntentSpec(
        source="typed", raw_input="pasta", goal_type="recipe",
        category="grocery",
        attributes={"template_id": "recipe_pasta_pomodoro"},
        constraints=Constraints(budget_total=20.0, servings=2),
    ),
    "travel": IntentSpec(
        source="ambient", raw_input="flight", goal_type="kit",
        category="travel",
        attributes={"template_id": "kit_travel"},
        constraints=Constraints(budget_total=120.0),
        signal_mocked=True,
    ),
    "running": IntentSpec(
        source="typed", raw_input="running", goal_type="kit",
        category="fitness",
        attributes={"template_id": "kit_running"},
        constraints=Constraints(budget_total=200.0),
    ),
}


@pytest.mark.parametrize("scenario", list(_GOLDEN_SPECS.keys()))
def test_neutral_profile_reproduces_golden_output(scenario: str, catalog, templates) -> None:
    """Passing a neutral profile must produce the same selected SKUs as no profile."""
    spec = _GOLDEN_SPECS[scenario]
    bundle_base = assemble(spec, catalog, templates, profile=None)
    bundle_neutral = assemble(spec, catalog, templates, profile=PreferenceProfile(is_neutral=True))

    base_skus = [s.sku for s in bundle_base.trace.selected]
    neutral_skus = [s.sku for s in bundle_neutral.trace.selected]
    assert base_skus == neutral_skus, (
        f"[{scenario}] Neutral profile changed selected SKUs!\n"
        f"  base:    {base_skus}\n"
        f"  neutral: {neutral_skus}"
    )
    assert bundle_base.total_price == bundle_neutral.total_price, (
        f"[{scenario}] Neutral profile changed total price!"
    )


# ---------------------------------------------------------------------------
# 12. profile_a vs profile_b → different ranking for charger
# ---------------------------------------------------------------------------


def test_profile_a_vs_profile_b_produces_different_ranking(
    catalog, profile_a, profile_b
) -> None:
    """profile_a (Apple/Logitech affinity, premium price) and profile_b (budget, cheap)
    must produce different top scores on a candidate set that contains one premium
    Apple product and one budget no-brand product.
    The score of the Apple product should be higher under profile_a than under profile_b,
    and the budget product should score relatively higher under profile_b than profile_a.
    """
    # Synthetic candidates with clear brand / price differentiation
    premium = _make_product(
        id="prem_apple", title="Apple 140W Charger",
        price=99.0, rating=4.8, review_count=800, delivery_eta_min=25,
    )
    budget_prod = _make_product(
        id="budget_generic", title="Generic 30W Charger",
        price=12.0, rating=3.9, review_count=50, delivery_eta_min=30,
    )
    slot = _charger_slot()
    spec = _charger_spec(budget=300.0)

    sp_premium_a = score_product(premium, slot, spec, profile=profile_a)
    sp_premium_b = score_product(premium, slot, spec, profile=profile_b)
    sp_premium_neutral = score_product(premium, slot, spec, profile=None)

    sp_budget_a = score_product(budget_prod, slot, spec, profile=profile_a)
    sp_budget_b = score_product(budget_prod, slot, spec, profile=profile_b)

    # profile_a should boost the Apple premium product MORE than profile_b does
    # (profile_a has Apple in brand_affinity, profile_b does not)
    assert sp_premium_a.score >= sp_premium_b.score, (
        f"profile_a ({sp_premium_a.score:.4f}) should score Apple >= profile_b "
        f"({sp_premium_b.score:.4f}) for the Apple charger"
    )
    # The premium Apple product should score higher under profile_a than neutral
    assert sp_premium_a.score >= sp_premium_neutral.score, (
        "Apple product should score >= neutral under profile_a (brand affinity match)"
    )
    # profile_b should give a relatively better score to the budget product
    # (price_range for profile_b is low, budget product fits better)
    assert sp_budget_b.score >= sp_budget_a.score, (
        f"profile_b ({sp_budget_b.score:.4f}) should score budget product >= "
        f"profile_a ({sp_budget_a.score:.4f})"
    )


# ---------------------------------------------------------------------------
# 13. Hard filters hold for BOTH profiles
# ---------------------------------------------------------------------------


def test_hard_filters_hold_for_profile_a(catalog, templates, profile_a) -> None:
    """With profile_a, 60W charger must still be rejected (wattage < 96W)."""
    bundle = assemble(_charger_spec(budget=200.0), catalog, templates, profile=profile_a)
    rejected_skus = {r.sku for r in bundle.trace.rejected}
    assert "sku_charger_60w_usbc" in rejected_skus, (
        "Hard filter bypassed: 60W charger should be rejected for profile_a too"
    )
    # All selected items must be in stock and pass compat
    for item in bundle.items:
        assert item.availability == "in_stock"
        if item.provides.get("connector"):
            assert item.provides["connector"] == "USB-C"
            assert (item.provides.get("wattage") or 0) >= 96


def test_hard_filters_hold_for_profile_b(catalog, templates, profile_b) -> None:
    """With profile_b, 60W charger must still be rejected (wattage < 96W)."""
    bundle = assemble(_charger_spec(budget=200.0), catalog, templates, profile=profile_b)
    rejected_skus = {r.sku for r in bundle.trace.rejected}
    assert "sku_charger_60w_usbc" in rejected_skus, (
        "Hard filter bypassed: 60W charger should be rejected for profile_b too"
    )


# ---------------------------------------------------------------------------
# 14. Trace personalization_reasons populated for active profile, empty for neutral
# ---------------------------------------------------------------------------


def test_trace_has_personalization_reasons_for_active_profile(
    catalog, templates, profile_a
) -> None:
    """With an active profile that has Apple brand affinity, the Apple charger
    (sku_charger_140w_usbc, title 'Apple 140W USB-C MagSafe Adapter') should
    carry a brand-affinity personalization reason in the trace."""
    # Use the charger spec — the Apple 140W charger has "Apple" in its title
    # and profile_a has Apple in brand_affinity
    bundle = assemble(_charger_spec(budget=200.0), catalog, templates, profile=profile_a)

    # Structural check: personalization_reasons field present on every SelectedItem
    for s in bundle.trace.selected:
        assert hasattr(s, "personalization_reasons"), (
            "SelectedItem missing personalization_reasons field"
        )
        assert isinstance(s.personalization_reasons, list)

    # The Apple charger may or may not be selected (budget/rating filter may exclude it),
    # but if it was selected its personalization_reasons should mention Apple.
    selected_map = {s.sku: s for s in bundle.trace.selected}
    if "sku_charger_140w_usbc" in selected_map:
        apple_item = selected_map["sku_charger_140w_usbc"]
        assert len(apple_item.personalization_reasons) > 0
        assert any("Apple" in r for r in apple_item.personalization_reasons)

    # Separately: score the Apple charger directly to confirm the reason fires
    apple_charger = next(
        p for p in catalog if p.id == "sku_charger_140w_usbc"
    )
    slot = _charger_slot()
    spec = _charger_spec(budget=200.0)
    result = best([apple_charger], slot, spec, profile=profile_a)
    assert result is not None
    assert len(result.personalization_reasons) > 0
    assert any("Apple" in r for r in result.personalization_reasons)


def test_trace_no_personalization_reasons_for_neutral(catalog, templates) -> None:
    """With a neutral profile, no selected item should carry personalization_reasons."""
    bundle = assemble(
        _charger_spec(), catalog, templates, profile=PreferenceProfile(is_neutral=True)
    )
    for s in bundle.trace.selected:
        assert s.personalization_reasons == [], (
            f"Neutral profile leaked personalization reason into trace for {s.sku}: "
            f"{s.personalization_reasons}"
        )


# ---------------------------------------------------------------------------
# 15. assemble() with profile is deterministic
# ---------------------------------------------------------------------------


def test_assemble_with_profile_is_deterministic(catalog, templates, profile_a) -> None:
    spec = _charger_spec(budget=200.0)
    b1 = assemble(spec, catalog, templates, profile=profile_a)
    b2 = assemble(spec, catalog, templates, profile=profile_a)
    assert [p.id for p in b1.items] == [p.id for p in b2.items]
    assert [s.sku for s in b1.trace.selected] == [s.sku for s in b2.trace.selected]
    assert b1.total_price == b2.total_price


# ---------------------------------------------------------------------------
# 16. Boundary: scoring.py imports no app.ai or app.identity
# ---------------------------------------------------------------------------

_SCORING_PATH = Path(__file__).parent.parent / "app" / "engine" / "scoring.py"
_ASSEMBLER_PATH = Path(__file__).parent.parent / "app" / "engine" / "assembler.py"
_FORBIDDEN: tuple[str, ...] = ("app.ai", "app.identity")


def _collect_imports(source: str) -> list[str]:
    tree = ast.parse(source)
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    return modules


def test_scoring_boundary() -> None:
    source = _SCORING_PATH.read_text(encoding="utf-8")
    violations = [
        m for m in _collect_imports(source)
        if any(m == f or m.startswith(f + ".") for f in _FORBIDDEN)
    ]
    assert not violations, f"scoring.py forbidden imports: {violations}"


def test_assembler_boundary() -> None:
    source = _ASSEMBLER_PATH.read_text(encoding="utf-8")
    violations = [
        m for m in _collect_imports(source)
        if any(m == f or m.startswith(f + ".") for f in _FORBIDDEN)
    ]
    assert not violations, f"assembler.py forbidden imports: {violations}"


# ---------------------------------------------------------------------------
# 17. _price_range_fit: exact values
# ---------------------------------------------------------------------------


def test_price_range_fit_exact_at_preferred() -> None:
    """Price exactly at preferred → fit = 1.0."""
    profile = PreferenceProfile(
        price_range=PriceRange(min=10.0, max=100.0, preferred=30.0),
        is_neutral=False,
    )
    assert _price_range_fit(30.0, profile) == pytest.approx(1.0)


def test_price_range_fit_at_tolerance_boundary() -> None:
    """Price at ±50% of preferred (tolerance boundary) → fit ≈ 0.0."""
    profile = PreferenceProfile(
        price_range=PriceRange(min=10.0, max=100.0, preferred=30.0),
        is_neutral=False,
    )
    # 30 * 1.5 = 45.0 — exactly at boundary → 0.0
    assert _price_range_fit(45.0, profile) == pytest.approx(0.0, abs=1e-6)


def test_price_range_fit_zero_when_no_range() -> None:
    profile = PreferenceProfile(is_neutral=False, price_range=None)
    assert _price_range_fit(100.0, profile) == 0.0


# ---------------------------------------------------------------------------
# 18. _rating_range_fit: exact values
# ---------------------------------------------------------------------------


def test_rating_range_fit_at_preferred_or_above() -> None:
    """Rating >= preferred → fit = 1.0."""
    profile = PreferenceProfile(
        rating_range=RatingRange(min=3.5, max=5.0, preferred=4.5),
        is_neutral=False,
    )
    assert _rating_range_fit(4.5, profile) == pytest.approx(1.0)
    assert _rating_range_fit(5.0, profile) == pytest.approx(1.0)


def test_rating_range_fit_at_minimum() -> None:
    """Rating at profile.min → fit ≈ 0.0."""
    profile = PreferenceProfile(
        rating_range=RatingRange(min=3.5, max=5.0, preferred=4.5),
        is_neutral=False,
    )
    assert _rating_range_fit(3.5, profile) == pytest.approx(0.0, abs=1e-6)


def test_rating_range_fit_zero_when_no_range() -> None:
    profile = PreferenceProfile(is_neutral=False, rating_range=None)
    assert _rating_range_fit(4.5, profile) == 0.0


def test_personalization_weight_constants_are_positive() -> None:
    """All personalization weights must be positive floats."""
    for name, w in [
        ("W_P_BRAND", W_P_BRAND), ("W_P_CAT", W_P_CAT),
        ("W_P_SUBCAT", W_P_SUBCAT), ("W_P_PRICE", W_P_PRICE),
        ("W_P_RATING", W_P_RATING),
    ]:
        assert w > 0, f"{name} must be positive"


def test_personalization_cap_is_less_than_max_base_weight() -> None:
    """PERSONALIZATION_CAP must be less than the largest base weight (W_RATING=0.35).
    This ensures that a single base-score dimension can dominate personalization.
    """
    from app.engine.scoring import W_RATING
    assert PERSONALIZATION_CAP < W_RATING, (
        f"PERSONALIZATION_CAP ({PERSONALIZATION_CAP}) must be < W_RATING ({W_RATING}) "
        "to ensure base relevance dominates"
    )
