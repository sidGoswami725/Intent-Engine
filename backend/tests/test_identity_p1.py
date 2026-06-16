"""tests/test_identity_p1.py — P1 identity & purchase-history foundation tests.

Covers:
  - All three personas load correctly from JSON seed files
  - user_a / user_b carry expected price/brand signals
  - user_c has no order history (cold-start)
  - Resolver returns header value; returns None when absent
  - get_order_history returns typed Order objects; unknown user → []
  - app/identity imports no app/engine or app/ai (import boundary)
  - Full existing suite is unaffected (run with: pytest --tb=short -q)
"""

from __future__ import annotations

import ast
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.contracts.models import Order, OrderItem, User
from app.identity.store import OrderStore, UserStore
from app.identity.resolver import get_user_id


# ---------------------------------------------------------------------------
# Persona loading
# ---------------------------------------------------------------------------

def test_user_a_loads() -> None:
    user = UserStore.get_user("user_a")
    assert user is not None
    assert isinstance(user, User)
    assert user.user_id == "user_a"
    assert user.display_name


def test_user_b_loads() -> None:
    user = UserStore.get_user("user_b")
    assert user is not None
    assert user.user_id == "user_b"


def test_user_c_loads() -> None:
    user = UserStore.get_user("user_c")
    assert user is not None
    assert user.user_id == "user_c"


def test_unknown_user_returns_none() -> None:
    assert UserStore.get_user("nobody_xyz") is None


def test_list_users_returns_all_three() -> None:
    users = UserStore.list_users()
    ids = {u.user_id for u in users}
    assert {"user_a", "user_b", "user_c"}.issubset(ids)


# ---------------------------------------------------------------------------
# Order history — types
# ---------------------------------------------------------------------------

def test_user_a_history_returns_typed_orders() -> None:
    orders = OrderStore.get_order_history("user_a")
    assert len(orders) >= 1
    for o in orders:
        assert isinstance(o, Order)
        assert isinstance(o.items, list)
        for item in o.items:
            assert isinstance(item, OrderItem)


def test_user_a_history_non_empty() -> None:
    orders = OrderStore.get_order_history("user_a")
    assert len(orders) >= 6, "user_a should have ≥6 orders"


def test_user_b_history_non_empty() -> None:
    orders = OrderStore.get_order_history("user_b")
    assert len(orders) >= 6, "user_b should have ≥6 orders"


def test_user_c_history_empty() -> None:
    """user_c is the cold-start persona — no purchase history."""
    orders = OrderStore.get_order_history("user_c")
    assert orders == [], f"user_c should have no orders, got {len(orders)}"


def test_unknown_user_history_empty() -> None:
    orders = OrderStore.get_order_history("ghost_user_99999")
    assert orders == []


# ---------------------------------------------------------------------------
# Price / brand signals — user_a (premium) vs user_b (budget)
# ---------------------------------------------------------------------------

def test_user_a_average_price_above_user_b() -> None:
    """user_a buys premium; average item price must exceed user_b's."""
    def avg_price(orders):
        prices = [item.price for o in orders for item in o.items]
        return sum(prices) / len(prices) if prices else 0.0

    avg_a = avg_price(OrderStore.get_order_history("user_a"))
    avg_b = avg_price(OrderStore.get_order_history("user_b"))
    assert avg_a > avg_b, (
        f"user_a avg price ({avg_a:.2f}) should exceed user_b ({avg_b:.2f})"
    )


def test_user_a_has_apple_or_logitech_brand() -> None:
    orders = OrderStore.get_order_history("user_a")
    brands = {item.brand for o in orders for item in o.items if item.brand}
    premium_brands = {"Apple", "Logitech"}
    assert brands & premium_brands, (
        f"user_a should have Apple or Logitech purchases, got: {brands}"
    )


def test_user_b_has_no_apple_or_logitech() -> None:
    orders = OrderStore.get_order_history("user_b")
    brands = {item.brand for o in orders for item in o.items if item.brand}
    premium_brands = {"Apple", "Logitech"}
    assert not (brands & premium_brands), (
        f"user_b should not have Apple/Logitech purchases, got: {brands}"
    )


def test_user_a_average_rating_above_43() -> None:
    orders = OrderStore.get_order_history("user_a")
    ratings = [item.rating for o in orders for item in o.items]
    avg = sum(ratings) / len(ratings)
    assert avg >= 4.3, f"user_a avg rating {avg:.2f} should be ≥4.3"


# ---------------------------------------------------------------------------
# Order history — order/items schema validation
# ---------------------------------------------------------------------------

def test_all_order_items_have_required_fields() -> None:
    for uid in ("user_a", "user_b"):
        for order in OrderStore.get_order_history(uid):
            for item in order.items:
                assert item.product_id
                assert item.title
                assert item.category
                assert item.subcategory
                assert item.price > 0
                assert 0.0 <= item.rating <= 5.0


def test_orders_sorted_newest_first() -> None:
    orders = OrderStore.get_order_history("user_a")
    timestamps = [o.timestamp for o in orders]
    assert timestamps == sorted(timestamps, reverse=True), (
        "Orders should be sorted newest-first"
    )


# ---------------------------------------------------------------------------
# Resolver
# ---------------------------------------------------------------------------

def _mock_request(headers: dict) -> MagicMock:
    req = MagicMock()
    req.headers = headers
    return req


def test_resolver_returns_header_value() -> None:
    req = _mock_request({"X-User-Id": "user_a"})
    assert get_user_id(req) == "user_a"


def test_resolver_case_insensitive_header() -> None:
    req = _mock_request({"x-user-id": "user_b"})
    assert get_user_id(req) == "user_b"


def test_resolver_strips_whitespace() -> None:
    req = _mock_request({"X-User-Id": "  user_a  "})
    assert get_user_id(req) == "user_a"


def test_resolver_returns_none_when_absent() -> None:
    req = _mock_request({})
    assert get_user_id(req) is None


def test_resolver_returns_none_for_empty_string() -> None:
    req = _mock_request({"X-User-Id": ""})
    assert get_user_id(req) is None


def test_resolver_returns_none_for_whitespace_only() -> None:
    req = _mock_request({"X-User-Id": "   "})
    assert get_user_id(req) is None


# ---------------------------------------------------------------------------
# Import boundary — app/identity must NOT import app/engine or app/ai
# ---------------------------------------------------------------------------

def _collect_imports(source: str) -> list[str]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    modules = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    return modules


@pytest.mark.parametrize("filename", ["store.py", "resolver.py", "__init__.py"])
def test_identity_does_not_import_engine_or_ai(filename: str) -> None:
    path = Path(__file__).parent.parent / "app" / "identity" / filename
    if not path.exists():
        pytest.skip(f"{filename} not found")
    source = path.read_text(encoding="utf-8")
    imports = _collect_imports(source)
    forbidden = ("app.engine", "app.ai")
    for imp in imports:
        for f in forbidden:
            assert not (imp == f or imp.startswith(f + ".")), (
                f"{filename} imports forbidden module: {imp!r}"
            )


# ---------------------------------------------------------------------------
# Contracts — new models available via app.contracts
# ---------------------------------------------------------------------------

def test_contracts_exports_user_order_orderitem() -> None:
    from app.contracts import Order, OrderItem, User  # noqa: F401
    # Just confirm they're importable and are Pydantic models
    from pydantic import BaseModel
    assert issubclass(User, BaseModel)
    assert issubclass(Order, BaseModel)
    assert issubclass(OrderItem, BaseModel)


def test_user_model_validates() -> None:
    u = User(user_id="u1", email="a@b.com", display_name="Test")
    assert u.explicit_prefs is None


def test_order_item_model_validates() -> None:
    item = OrderItem(
        product_id="sku_001", title="Widget", brand="Acme",
        category="electronics", subcategory="charger",
        price=29.99, rating=4.5,
    )
    assert item.brand == "Acme"


def test_order_model_auto_generates_order_id() -> None:
    order = Order(user_id="u1", timestamp="2026-01-01T00:00:00Z")
    assert order.order_id  # non-empty UUID
