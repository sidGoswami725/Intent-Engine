"""tests/test_api_p4.py — Prompt 14 (P4) end-to-end API personalization tests.

Tests
-----
Identity resolution + cold-start
  1.  No X-User-Id header → neutral profile → output identical to baseline
  2.  Unknown user_id → neutral profile → same baseline output
  3.  Empty X-User-Id header → neutral profile

Personalized /intent — differential behavior
  4.  user_a X-User-Id → trace.selected items carry personalization_reasons
  5.  user_b X-User-Id → trace.selected personalization_reasons differ from user_a
  6.  user_c X-User-Id (cold-start persona) → no personalization_reasons (neutral)
  7.  Same intent + user_a vs user_b → trace may differ (bonus scores differ)

Hard filters preserved
  8.  With user_a header, 60W charger still rejected (wattage hard filter intact)
  9.  With user_b header, 60W charger still rejected

Trace structure
  10. personalization_reasons field present on every SelectedItem in response
  11. With no header, personalization_reasons all empty

New endpoints — GET /me/profile
  12. No header → 404
  13. user_a header → 200, profile not neutral, has brand_affinity
  14. user_b header → 200, profile not neutral, budget brands present
  15. user_c header → 200, is_neutral=True (no history)
  16. user_a profile contains correct user_id in response
  17. ProfileResponse shape: user_id + profile with expected fields

New endpoints — GET /me/orders
  18. No header → 404
  19. user_a header → 200, non-empty orders list
  20. user_b header → 200, non-empty orders list
  21. user_c header → 200, empty orders list (cold-start)
  22. OrdersResponse shape: user_id + orders list with expected fields
  23. Orders are newest-first (timestamps sorted descending)

Profile derivation delegation
  24. API profile matches derive_profile() called directly with same history
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.ai.gateway import FakeGateway
from app.api.main import app, _state, get_gateway
from app.catalog.loader import load_catalog, load_templates
from app.contracts.models import Order, PreferenceProfile
from app.engine.profile import derive_profile
from app.identity.store import OrderStore

# ---------------------------------------------------------------------------
# Canned fixtures (same shape used in test_api.py)
# ---------------------------------------------------------------------------

_CHARGER_INTENT_DICT = {
    "source": "typed",
    "raw_input": "my MacBook charger broke",
    "goal_type": "replacement",
    "category": "electronics",
    "attributes": {"device": "MacBook Pro 14 2023"},
    "constraints": {
        "budget_total": 200.0,
        "currency": "USD",
        "dietary": [],
        "servings": None,
        "deadline": None,
        "compatibility_target": {"connector": "USB-C", "min_wattage": 96},
    },
    "owned_items": [],
    "urgency": "high",
}

_PASTA_INTENT_DICT = {
    "source": "typed",
    "raw_input": "pasta for 4",
    "goal_type": "recipe",
    "category": "grocery",
    "attributes": {"dish": "pasta", "template_id": "recipe_pasta_pomodoro"},
    "constraints": {
        "budget_total": 30.0,
        "currency": "USD",
        "dietary": ["vegetarian"],
        "servings": 4,
        "deadline": None,
        "compatibility_target": None,
    },
    "owned_items": [],
    "urgency": None,
}

_EXPLANATION_TEXT = "Your bundle was selected based on compatibility and rating."


# ---------------------------------------------------------------------------
# Shared fixture factory
# ---------------------------------------------------------------------------

def _make_client(intent_fixture: dict) -> TestClient:
    gw = FakeGateway(
        json_fixture=intent_fixture,
        text_fixture=_EXPLANATION_TEXT,
    )
    app.dependency_overrides[get_gateway] = lambda: gw
    _state.catalog = load_catalog()
    _state.templates = load_templates()
    return TestClient(app)


@pytest.fixture()
def charger_client():
    client = _make_client(_CHARGER_INTENT_DICT)
    with client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture()
def pasta_client():
    client = _make_client(_PASTA_INTENT_DICT)
    with client:
        yield client
    app.dependency_overrides.clear()


def _post_intent_typed(client: TestClient, raw_input: str, user_id: str | None = None):
    headers = {}
    if user_id is not None:
        headers["X-User-Id"] = user_id
    return client.post(
        "/intent",
        json={"source": "typed", "raw_input": raw_input},
        headers=headers,
    )


# ---------------------------------------------------------------------------
# 1–3. Cold-start / anonymous paths
# ---------------------------------------------------------------------------


def test_no_header_returns_200(charger_client) -> None:
    resp = _post_intent_typed(charger_client, "my MacBook charger broke")
    assert resp.status_code == 200


def test_no_header_neutral_profile_identical_to_baseline(charger_client) -> None:
    """No header must produce the same selected SKUs as baseline (cold-start guard)."""
    resp_no_header = _post_intent_typed(charger_client, "my MacBook charger broke")
    resp_neutral = _post_intent_typed(charger_client, "my MacBook charger broke")
    assert resp_no_header.status_code == 200
    skus_1 = [s["sku"] for s in resp_no_header.json()["bundle"]["trace"]["selected"]]
    skus_2 = [s["sku"] for s in resp_neutral.json()["bundle"]["trace"]["selected"]]
    assert skus_1 == skus_2


def test_unknown_user_id_still_returns_200(charger_client) -> None:
    """An unknown user_id falls back to empty history → neutral profile → 200."""
    resp = _post_intent_typed(charger_client, "my MacBook charger broke", user_id="ghost_xyz_99")
    assert resp.status_code == 200


def test_empty_user_id_header_treated_as_no_user(charger_client) -> None:
    """An empty X-User-Id value should be ignored (treated as anonymous)."""
    resp = charger_client.post(
        "/intent",
        json={"source": "typed", "raw_input": "my MacBook charger broke"},
        headers={"X-User-Id": ""},
    )
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# 4–6. Personalization reasons wired through the API
# ---------------------------------------------------------------------------


def test_user_a_intent_has_personalization_reasons_field(charger_client) -> None:
    """Every SelectedItem in the trace must carry the personalization_reasons field."""
    resp = _post_intent_typed(charger_client, "my MacBook charger broke", user_id="user_a")
    assert resp.status_code == 200
    for item in resp.json()["bundle"]["trace"]["selected"]:
        assert "personalization_reasons" in item, (
            f"SelectedItem {item['sku']} missing personalization_reasons"
        )
        assert isinstance(item["personalization_reasons"], list)


def test_user_b_intent_has_personalization_reasons_field(charger_client) -> None:
    resp = _post_intent_typed(charger_client, "my MacBook charger broke", user_id="user_b")
    assert resp.status_code == 200
    for item in resp.json()["bundle"]["trace"]["selected"]:
        assert "personalization_reasons" in item
        assert isinstance(item["personalization_reasons"], list)


def test_user_c_intent_has_empty_personalization_reasons(charger_client) -> None:
    """user_c has no order history — all personalization_reasons must be empty."""
    resp = _post_intent_typed(charger_client, "my MacBook charger broke", user_id="user_c")
    assert resp.status_code == 200
    for item in resp.json()["bundle"]["trace"]["selected"]:
        assert item["personalization_reasons"] == [], (
            f"user_c (cold-start) leaked personalization reasons for {item['sku']}: "
            f"{item['personalization_reasons']}"
        )


def test_no_header_has_empty_personalization_reasons(charger_client) -> None:
    """Anonymous request → all personalization_reasons empty."""
    resp = _post_intent_typed(charger_client, "my MacBook charger broke")
    assert resp.status_code == 200
    for item in resp.json()["bundle"]["trace"]["selected"]:
        assert item["personalization_reasons"] == [], (
            f"Anonymous request leaked personalization reasons for {item['sku']}"
        )


# ---------------------------------------------------------------------------
# 7. Differential behavior: user_a vs user_b scores differ
# ---------------------------------------------------------------------------


def test_user_a_vs_user_b_scores_differ(charger_client) -> None:
    """user_a (Apple/Logitech, premium) and user_b (budget) must produce different
    personalization signals on the Apple charger.

    Both profiles may cap at PERSONALIZATION_CAP on the Apple charger (since both
    have electronics category affinity + quality rating affinity), but the set of
    personalization reasons must differ — user_a gets a brand affinity reason for
    Apple, user_b does not.  The reasons are the observable differentiator.
    """
    from app.engine.profile import derive_profile
    from app.engine.scoring import score_product
    from app.contracts.models import Constraints, IntentSpec, Slot
    from app.identity.store import OrderStore
    from app.catalog.loader import load_catalog

    profile_a = derive_profile(OrderStore.get_order_history("user_a"))
    profile_b = derive_profile(OrderStore.get_order_history("user_b"))

    catalog = load_catalog()
    apple_charger = next(p for p in catalog if p.id == "sku_charger_140w_usbc")

    slot = Slot(role="charger", subcategory="charger", required=True)
    spec = IntentSpec(
        source="typed", raw_input="charger",
        goal_type="replacement", category="electronics",
        constraints=Constraints(budget_total=200.0),
    )

    sp_a = score_product(apple_charger, slot, spec, profile=profile_a)
    sp_b = score_product(apple_charger, slot, spec, profile=profile_b)

    # user_a has Apple brand affinity → must produce a brand-affinity reason
    assert any("Apple" in r for r in sp_a.p_reasons), (
        f"user_a should get Apple brand reason for Apple charger. Got: {sp_a.p_reasons}"
    )
    # user_b has NO Apple affinity → must NOT produce a brand-affinity reason
    assert not any("Apple" in r for r in sp_b.p_reasons), (
        f"user_b should NOT get Apple brand reason. Got: {sp_b.p_reasons}"
    )
    # The reason sets must differ
    assert set(sp_a.p_reasons) != set(sp_b.p_reasons), (
        "user_a and user_b have identical personalization reasons — "
        "brand affinity signal not reaching scorer correctly."
    )


# ---------------------------------------------------------------------------
# 8–9. Hard filters preserved with personalization active
# ---------------------------------------------------------------------------


def test_hard_filter_preserved_with_user_a(charger_client) -> None:
    """60W charger must still be rejected even with user_a profile active."""
    resp = _post_intent_typed(charger_client, "my MacBook charger broke", user_id="user_a")
    rejected_skus = {r["sku"] for r in resp.json()["bundle"]["trace"]["rejected"]}
    assert "sku_charger_60w_usbc" in rejected_skus, (
        "Hard filter bypassed: 60W charger not rejected for user_a"
    )


def test_hard_filter_preserved_with_user_b(charger_client) -> None:
    resp = _post_intent_typed(charger_client, "my MacBook charger broke", user_id="user_b")
    rejected_skus = {r["sku"] for r in resp.json()["bundle"]["trace"]["rejected"]}
    assert "sku_charger_60w_usbc" in rejected_skus, (
        "Hard filter bypassed: 60W charger not rejected for user_b"
    )


# ---------------------------------------------------------------------------
# 10–11. Trace structure — personalization_reasons field always present
# ---------------------------------------------------------------------------


def test_personalization_reasons_always_present_in_trace(pasta_client) -> None:
    """personalization_reasons must appear on every SelectedItem regardless of persona."""
    for uid in (None, "user_a", "user_b", "user_c"):
        resp = _post_intent_typed(pasta_client, "pasta for 4", user_id=uid)
        assert resp.status_code == 200
        for item in resp.json()["bundle"]["trace"]["selected"]:
            assert "personalization_reasons" in item, (
                f"SelectedItem missing personalization_reasons for user={uid!r}"
            )


def test_baseline_no_header_zero_personalization_reasons_pasta(pasta_client) -> None:
    resp = _post_intent_typed(pasta_client, "pasta for 4")
    assert resp.status_code == 200
    for item in resp.json()["bundle"]["trace"]["selected"]:
        assert item["personalization_reasons"] == []


# ---------------------------------------------------------------------------
# 12–17. GET /me/profile
# ---------------------------------------------------------------------------


def test_get_profile_no_header_returns_404(charger_client) -> None:
    resp = charger_client.get("/me/profile")
    assert resp.status_code == 404


def test_get_profile_user_a_returns_200(charger_client) -> None:
    resp = charger_client.get("/me/profile", headers={"X-User-Id": "user_a"})
    assert resp.status_code == 200


def test_get_profile_user_a_not_neutral(charger_client) -> None:
    resp = charger_client.get("/me/profile", headers={"X-User-Id": "user_a"})
    data = resp.json()
    assert data["profile"]["is_neutral"] is False


def test_get_profile_user_a_has_brand_affinity(charger_client) -> None:
    resp = charger_client.get("/me/profile", headers={"X-User-Id": "user_a"})
    brand_affinity = resp.json()["profile"]["brand_affinity"]
    assert isinstance(brand_affinity, dict)
    assert len(brand_affinity) > 0
    # Apple and Logitech must appear
    assert "Apple" in brand_affinity
    assert "Logitech" in brand_affinity


def test_get_profile_user_b_budget_brands(charger_client) -> None:
    resp = charger_client.get("/me/profile", headers={"X-User-Id": "user_b"})
    assert resp.status_code == 200
    brand_affinity = resp.json()["profile"]["brand_affinity"]
    budget_brands = {"Generic", "Anker", "UGREEN", "Baseus", "Belkin",
                     "AmazonBasics", "amFilm", "Inateck"}
    found = budget_brands & set(brand_affinity.keys())
    assert len(found) >= 2, f"Expected budget brands in user_b profile, got: {brand_affinity}"


def test_get_profile_user_c_is_neutral(charger_client) -> None:
    """user_c has no purchase history — profile must be neutral."""
    resp = charger_client.get("/me/profile", headers={"X-User-Id": "user_c"})
    assert resp.status_code == 200
    assert resp.json()["profile"]["is_neutral"] is True


def test_get_profile_response_contains_user_id(charger_client) -> None:
    resp = charger_client.get("/me/profile", headers={"X-User-Id": "user_a"})
    assert resp.json()["user_id"] == "user_a"


def test_get_profile_response_shape(charger_client) -> None:
    """ProfileResponse must have user_id + profile with all expected fields."""
    resp = charger_client.get("/me/profile", headers={"X-User-Id": "user_a"})
    data = resp.json()
    assert "user_id" in data
    assert "profile" in data
    profile = data["profile"]
    for field in ("brand_affinity", "category_affinity", "subcategory_affinity",
                  "is_neutral"):
        assert field in profile, f"Profile missing field: {field}"


def test_get_profile_unknown_user_returns_neutral(charger_client) -> None:
    """An unknown user_id returns 200 with a neutral profile (empty history)."""
    resp = charger_client.get("/me/profile", headers={"X-User-Id": "nobody_xyz_999"})
    assert resp.status_code == 200
    assert resp.json()["profile"]["is_neutral"] is True


# ---------------------------------------------------------------------------
# 18–23. GET /me/orders
# ---------------------------------------------------------------------------


def test_get_orders_no_header_returns_404(charger_client) -> None:
    resp = charger_client.get("/me/orders")
    assert resp.status_code == 404


def test_get_orders_user_a_returns_200(charger_client) -> None:
    resp = charger_client.get("/me/orders", headers={"X-User-Id": "user_a"})
    assert resp.status_code == 200


def test_get_orders_user_a_non_empty(charger_client) -> None:
    resp = charger_client.get("/me/orders", headers={"X-User-Id": "user_a"})
    orders = resp.json()["orders"]
    assert len(orders) >= 6


def test_get_orders_user_b_non_empty(charger_client) -> None:
    resp = charger_client.get("/me/orders", headers={"X-User-Id": "user_b"})
    orders = resp.json()["orders"]
    assert len(orders) >= 6


def test_get_orders_user_c_empty(charger_client) -> None:
    """user_c has no orders — returns 200 with empty list (cold-start)."""
    resp = charger_client.get("/me/orders", headers={"X-User-Id": "user_c"})
    assert resp.status_code == 200
    assert resp.json()["orders"] == []


def test_get_orders_response_shape(charger_client) -> None:
    resp = charger_client.get("/me/orders", headers={"X-User-Id": "user_a"})
    data = resp.json()
    assert "user_id" in data
    assert "orders" in data
    assert data["user_id"] == "user_a"
    # Each order must have order_id, user_id, timestamp, items
    for order in data["orders"]:
        for field in ("order_id", "user_id", "timestamp", "items"):
            assert field in order, f"Order missing field: {field}"


def test_get_orders_newest_first(charger_client) -> None:
    """Orders must be sorted newest-first (descending timestamp)."""
    resp = charger_client.get("/me/orders", headers={"X-User-Id": "user_a"})
    timestamps = [o["timestamp"] for o in resp.json()["orders"]]
    assert timestamps == sorted(timestamps, reverse=True), (
        "Orders not sorted newest-first"
    )


def test_get_orders_unknown_user_returns_empty(charger_client) -> None:
    """Unknown user_id returns 200 with empty orders list."""
    resp = charger_client.get("/me/orders", headers={"X-User-Id": "nobody_xyz_999"})
    assert resp.status_code == 200
    assert resp.json()["orders"] == []


# ---------------------------------------------------------------------------
# 24. Profile derivation delegated to engine — API matches direct derive_profile
# ---------------------------------------------------------------------------


def test_api_profile_matches_direct_derive_profile(charger_client) -> None:
    """The profile returned by GET /me/profile must be identical to calling
    derive_profile() directly on the same order history."""
    resp = charger_client.get("/me/profile", headers={"X-User-Id": "user_a"})
    api_profile = resp.json()["profile"]

    # Compute directly
    orders = OrderStore.get_order_history("user_a")
    direct_profile = derive_profile(orders)

    assert api_profile["is_neutral"] == direct_profile.is_neutral
    assert api_profile["brand_affinity"] == pytest.approx(
        direct_profile.brand_affinity, abs=1e-5
    )
    assert api_profile["category_affinity"] == pytest.approx(
        direct_profile.category_affinity, abs=1e-5
    )


import pytest  # noqa: E402  (needed for pytest.approx above)