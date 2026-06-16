"""tests/test_api.py — end-to-end integration tests for the FastAPI app.

Uses FastAPI's TestClient and FakeGateway (no real LLM, no network).

Covers:
  - POST /intent typed: charger flow → bundle with 96W selected, 60W rejected
  - POST /intent typed: pasta flow → grocery bundle with required slots filled
  - POST /intent page: pasted HTML → recipe bundle
  - POST /ambient/simulate: flight event → travel kit bundle
  - POST /confirm: returns mock order {order_id, status:"confirmed", eta}
  - GET /catalog: returns list of products
  - GET /health: 200 OK
  - Every response bundle has a populated trace (INV-06)
  - No LLM call selects or ranks products (FakeGateway JSON calls only in adapters)
  - Ambient response carries signal_mocked=True (INV-09)
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.ai.gateway import FakeGateway
from app.api.main import app, _state, get_gateway
from app.catalog.loader import load_catalog, load_templates


# ---------------------------------------------------------------------------
# Canned AI fixtures — what a real LLM would return for each demo input
# ---------------------------------------------------------------------------

_CHARGER_INTENT_DICT = {
    "source": "typed",
    "raw_input": "my MacBook charger broke",
    "goal_type": "replacement",
    "category": "electronics",
    "attributes": {"device": "MacBook Pro 14 2023"},
    "constraints": {
        "budget_total": 80.0,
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
    "raw_input": "pasta for 4 tonight, one veg",
    "goal_type": "recipe",
    "category": "grocery",
    "attributes": {"dish": "pasta", "template_id": "recipe_pasta_pomodoro"},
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

_PAGE_RECIPE_DICT = {
    "recipe_name": "Spaghetti Pomodoro",
    "servings": 4,
    "dietary_flags": ["vegetarian"],
    "ingredients": [
        {"name": "spaghetti", "quantity": 400, "unit": "g"},
        {"name": "canned tomatoes", "quantity": 800, "unit": "g"},
    ],
    "owned_items": ["olive oil", "salt"],
}

_CANNED_HTML = """
<html><body>
<h1>Spaghetti Pomodoro</h1><p>Serves 4. Vegetarian Italian pasta.</p>
<ul><li>400g spaghetti</li><li>800g canned tomatoes</li></ul>
<p>Pantry: olive oil, salt</p>
</body></html>
"""

_FLIGHT_EVENT = {
    "event_type": "flight",
    "timestamp": "2026-06-14T08:00:00Z",
    "payload": {"depart": "BLR", "dest": "DEL", "duration_hrs": 2, "date": "tomorrow"},
}

_EXPLANATION_TEXT = "Your bundle was selected based on compatibility and rating."


# ---------------------------------------------------------------------------
# Test client fixture with dependency override
# ---------------------------------------------------------------------------

@pytest.fixture()
def charger_client():
    """TestClient with FakeGateway returning the charger intent fixture."""
    gw = FakeGateway(
        json_fixture=_CHARGER_INTENT_DICT,
        text_fixture=_EXPLANATION_TEXT,
    )
    app.dependency_overrides[get_gateway] = lambda: gw
    _state.catalog = load_catalog()
    _state.templates = load_templates()
    with TestClient(app) as client:
        yield client, gw
    app.dependency_overrides.clear()


@pytest.fixture()
def pasta_client():
    """TestClient with FakeGateway returning the pasta intent fixture."""
    gw = FakeGateway(
        json_fixture=_PASTA_INTENT_DICT,
        text_fixture=_EXPLANATION_TEXT,
    )
    app.dependency_overrides[get_gateway] = lambda: gw
    _state.catalog = load_catalog()
    _state.templates = load_templates()
    with TestClient(app) as client:
        yield client, gw
    app.dependency_overrides.clear()


@pytest.fixture()
def page_client():
    """TestClient with FakeGateway that returns page recipe dict for json calls."""
    gw = FakeGateway(
        json_fixture=_PAGE_RECIPE_DICT,
        text_fixture=_EXPLANATION_TEXT,
    )
    app.dependency_overrides[get_gateway] = lambda: gw
    _state.catalog = load_catalog()
    _state.templates = load_templates()
    with TestClient(app) as client:
        yield client, gw
    app.dependency_overrides.clear()


@pytest.fixture()
def ambient_client():
    """TestClient with FakeGateway for ambient flow (no JSON fixture needed)."""
    gw = FakeGateway(text_fixture=_EXPLANATION_TEXT)
    app.dependency_overrides[get_gateway] = lambda: gw
    _state.catalog = load_catalog()
    _state.templates = load_templates()
    with TestClient(app) as client:
        yield client, gw
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# GET /health
# ---------------------------------------------------------------------------

def test_health_returns_200(charger_client):
    client, _ = charger_client
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


# ---------------------------------------------------------------------------
# GET /catalog
# ---------------------------------------------------------------------------

def test_catalog_returns_list(charger_client):
    client, _ = charger_client
    resp = client.get("/catalog")
    assert resp.status_code == 200
    items = resp.json()
    assert isinstance(items, list)
    assert len(items) >= 20


# ---------------------------------------------------------------------------
# POST /intent — charger flow
# ---------------------------------------------------------------------------

def test_charger_intent_returns_200(charger_client):
    client, _ = charger_client
    resp = client.post("/intent", json={
        "source": "typed",
        "raw_input": "my MacBook charger broke",
    })
    assert resp.status_code == 200


def test_charger_intent_response_has_intent_spec(charger_client):
    client, _ = charger_client
    data = client.post("/intent", json={
        "source": "typed", "raw_input": "my MacBook charger broke"
    }).json()
    assert "intent_spec" in data
    assert data["intent_spec"]["goal_type"] == "replacement"
    assert data["intent_spec"]["category"] == "electronics"


def test_charger_bundle_has_trace(charger_client):
    client, _ = charger_client
    data = client.post("/intent", json={
        "source": "typed", "raw_input": "my MacBook charger broke"
    }).json()
    bundle = data["bundle"]
    assert "trace" in bundle
    assert bundle["trace"] is not None
    assert "selected" in bundle["trace"]
    assert "rejected" in bundle["trace"]


def test_charger_96w_in_selected(charger_client):
    client, _ = charger_client
    data = client.post("/intent", json={
        "source": "typed", "raw_input": "my MacBook charger broke"
    }).json()
    selected_skus = [s["sku"] for s in data["bundle"]["trace"]["selected"]]
    assert "sku_charger_96w_usbc" in selected_skus


def test_charger_60w_in_rejected(charger_client):
    client, _ = charger_client
    data = client.post("/intent", json={
        "source": "typed", "raw_input": "my MacBook charger broke"
    }).json()
    rejected_skus = [r["sku"] for r in data["bundle"]["trace"]["rejected"]]
    assert "sku_charger_60w_usbc" in rejected_skus


def test_charger_60w_rejection_mentions_wattage(charger_client):
    client, _ = charger_client
    data = client.post("/intent", json={
        "source": "typed", "raw_input": "my MacBook charger broke"
    }).json()
    rejected_map = {r["sku"]: r["reason"] for r in data["bundle"]["trace"]["rejected"]}
    reason = rejected_map.get("sku_charger_60w_usbc", "").lower()
    assert "watt" in reason


def test_charger_bundle_has_explanation(charger_client):
    client, _ = charger_client
    data = client.post("/intent", json={
        "source": "typed", "raw_input": "my MacBook charger broke"
    }).json()
    assert data["bundle"]["explanation"] == _EXPLANATION_TEXT


def test_charger_no_llm_call_selects_products(charger_client):
    """FakeGateway JSON calls go only to adapters (intent extraction).
    The engine.assemble() is deterministic — no JSON call for product selection."""
    client, gw = charger_client
    client.post("/intent", json={"source": "typed", "raw_input": "my MacBook charger broke"})
    # Only 1 JSON call (intent extraction by typed adapter)
    # The text call is the explainer
    assert len(gw.json_calls) == 1   # adapter only
    assert len(gw.text_calls) == 1   # explainer only


# ---------------------------------------------------------------------------
# POST /intent — pasta flow
# ---------------------------------------------------------------------------

def test_pasta_intent_returns_200(pasta_client):
    client, _ = pasta_client
    resp = client.post("/intent", json={
        "source": "typed", "raw_input": "pasta for 4 tonight, one veg"
    })
    assert resp.status_code == 200


def test_pasta_bundle_has_trace(pasta_client):
    client, _ = pasta_client
    data = client.post("/intent", json={
        "source": "typed", "raw_input": "pasta for 4 tonight, one veg"
    }).json()
    assert data["bundle"]["trace"] is not None


def test_pasta_required_slots_in_selected(pasta_client):
    client, _ = pasta_client
    data = client.post("/intent", json={
        "source": "typed", "raw_input": "pasta for 4 tonight, one veg"
    }).json()
    selected_slots = [s["slot"] for s in data["bundle"]["trace"]["selected"]]
    for slot in ("pasta", "sauce", "oil"):
        assert slot in selected_slots, f"Required slot '{slot}' missing"


def test_pasta_items_are_grocery(pasta_client):
    client, _ = pasta_client
    data = client.post("/intent", json={
        "source": "typed", "raw_input": "pasta for 4 tonight, one veg"
    }).json()
    for item in data["bundle"]["items"]:
        assert item["category"] == "grocery"


def test_pasta_explanation_present(pasta_client):
    client, _ = pasta_client
    data = client.post("/intent", json={
        "source": "typed", "raw_input": "pasta for 4 tonight, one veg"
    }).json()
    assert data["bundle"]["explanation"] is not None


# ---------------------------------------------------------------------------
# POST /intent — page flow
# ---------------------------------------------------------------------------

def test_page_intent_returns_200(page_client):
    client, _ = page_client
    resp = client.post("/intent", json={
        "source": "page",
        "html": _CANNED_HTML,
    })
    assert resp.status_code == 200


def test_page_intent_goal_type_is_recipe(page_client):
    client, _ = page_client
    data = client.post("/intent", json={"source": "page", "html": _CANNED_HTML}).json()
    assert data["intent_spec"]["goal_type"] == "recipe"


def test_page_bundle_has_trace(page_client):
    client, _ = page_client
    data = client.post("/intent", json={"source": "page", "html": _CANNED_HTML}).json()
    assert data["bundle"]["trace"] is not None


def test_page_source_in_intent_spec(page_client):
    client, _ = page_client
    data = client.post("/intent", json={"source": "page", "html": _CANNED_HTML}).json()
    assert data["intent_spec"]["source"] == "page"


# ---------------------------------------------------------------------------
# POST /ambient/simulate
# ---------------------------------------------------------------------------

def test_ambient_simulate_returns_200(ambient_client):
    client, _ = ambient_client
    resp = client.post("/ambient/simulate", json=_FLIGHT_EVENT)
    assert resp.status_code == 200


def test_ambient_simulate_goal_type_is_kit(ambient_client):
    client, _ = ambient_client
    data = client.post("/ambient/simulate", json=_FLIGHT_EVENT).json()
    assert data["intent_spec"]["goal_type"] == "kit"


def test_ambient_simulate_signal_mocked_true(ambient_client):
    client, _ = ambient_client
    data = client.post("/ambient/simulate", json=_FLIGHT_EVENT).json()
    assert data["intent_spec"]["signal_mocked"] is True


def test_ambient_simulate_bundle_has_trace(ambient_client):
    client, _ = ambient_client
    data = client.post("/ambient/simulate", json=_FLIGHT_EVENT).json()
    assert data["bundle"]["trace"] is not None


def test_ambient_simulate_no_json_gateway_calls(ambient_client):
    """Ambient adapter uses rule table — no LLM JSON call needed."""
    client, gw = ambient_client
    client.post("/ambient/simulate", json=_FLIGHT_EVENT)
    assert len(gw.json_calls) == 0   # ambient needs no extraction call
    assert len(gw.text_calls) == 1   # only the explainer


def test_ambient_unknown_event_returns_422(ambient_client):
    client, _ = ambient_client
    resp = client.post("/ambient/simulate", json={"event_type": "earthquake", "payload": {}})
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# POST /confirm
# ---------------------------------------------------------------------------

def test_confirm_returns_200(charger_client):
    client, _ = charger_client
    resp = client.post("/confirm", json={"bundle_id": "test-bundle-123"})
    assert resp.status_code == 200


def test_confirm_returns_confirmed_status(charger_client):
    client, _ = charger_client
    data = client.post("/confirm", json={"bundle_id": "test-bundle-123"}).json()
    assert data["status"] == "confirmed"


def test_confirm_has_order_id(charger_client):
    client, _ = charger_client
    data = client.post("/confirm", json={"bundle_id": "test-bundle-123"}).json()
    assert "order_id" in data
    assert data["order_id"].startswith("ORD-")


def test_confirm_has_eta(charger_client):
    client, _ = charger_client
    data = client.post("/confirm", json={"bundle_id": "test-bundle-123"}).json()
    assert data.get("eta") is not None


# ---------------------------------------------------------------------------
# Validation errors
# ---------------------------------------------------------------------------

def test_typed_without_raw_input_returns_422(charger_client):
    client, _ = charger_client
    resp = client.post("/intent", json={"source": "typed"})
    assert resp.status_code == 422


def test_page_without_content_returns_422(page_client):
    client, _ = page_client
    resp = client.post("/intent", json={"source": "page"})
    assert resp.status_code == 422


def test_ambient_without_event_returns_422(ambient_client):
    client, _ = ambient_client
    resp = client.post("/intent", json={"source": "ambient"})
    assert resp.status_code == 422
