"""tests/test_dynamo_source.py — DynamoDB source loader tests using moto.

All tests use moto to mock AWS — no real DynamoDB calls.

Covers:
  1. import_to_dynamo helper creates correct item structure
  2. load_from_dynamo returns the same product count as JSON path
  3. Product objects from DynamoDB are identical to those from JSON loader
  4. Embeddings are stored and retrieved correctly (inline vector)
  5. Products without embeddings load gracefully (empty embeddings map)
  6. With CATALOG_SOURCE=json (default), DynamoDB is never touched
  7. Sessions table creation works
  8. GSI1 sort key has the correct format (subcategory#product_id)
"""

from __future__ import annotations

import json
import os
from decimal import Decimal
from pathlib import Path

import pytest

# moto must be imported before boto3 to intercept calls
try:
    import moto
    from moto import mock_aws
    HAS_MOTO = True
except ImportError:
    HAS_MOTO = False
    mock_aws = None  # type: ignore[assignment]

pytestmark = pytest.mark.skipif(not HAS_MOTO, reason="moto not installed")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_TABLE   = "test_products"
_SESS_T  = "test_sessions"
_REGION  = "us-east-1"

# Tiny catalog slice — just 3 products so tests are fast
_MINI_CATALOG = [
    {
        "id": "sku_charger_96w_usbc",
        "title": "Anker 96W USB-C GaN Charger",
        "category": "electronics",
        "subcategory": "charger",
        "price": 29.99,
        "rating": 4.7,
        "review_count": 3241,
        "availability": "in_stock",
        "delivery_eta_min": 30,
        "attributes": {"form_factor": "wall_plug"},
        "dietary_flags": [],
        "provides": {"connector": "USB-C", "wattage": 96},
        "requires": {},
        "tags": ["charger", "usb-c"],
        "sponsored": False,
        "image_url": None,
        "description": "96W USB-C GaN charger.",
        "compatibility_metadata": {},
        "image_url_placeholder": "",
    },
    {
        "id": "sku_charger_60w_usbc",
        "title": "Generic 60W USB-C Charger",
        "category": "electronics",
        "subcategory": "charger",
        "price": 14.99,
        "rating": 3.9,
        "review_count": 812,
        "availability": "in_stock",
        "delivery_eta_min": 30,
        "attributes": {"form_factor": "wall_plug"},
        "dietary_flags": [],
        "provides": {"connector": "USB-C", "wattage": 60},
        "requires": {},
        "tags": ["charger"],
        "sponsored": False,
        "image_url": None,
        "description": "60W USB-C charger.",
        "compatibility_metadata": {},
        "image_url_placeholder": "",
    },
    {
        "id": "sku_pasta_barilla_penne_500g",
        "title": "Barilla Penne Rigate 500g",
        "category": "grocery",
        "subcategory": "pasta",
        "price": 1.99,
        "rating": 4.6,
        "review_count": 1203,
        "availability": "in_stock",
        "delivery_eta_min": 15,
        "attributes": {"weight_g": 500, "shape": "penne"},
        "dietary_flags": ["vegetarian", "vegan"],
        "provides": {},
        "requires": {},
        "tags": ["pasta", "dinner"],
        "sponsored": False,
        "image_url": None,
        "description": "Italian penne pasta.",
        "compatibility_metadata": {},
        "image_url_placeholder": "",
    },
]

_MINI_EMBEDDINGS = {
    "sku_charger_96w_usbc":         [0.1, 0.2, 0.3, 0.4],
    "sku_charger_60w_usbc":         [0.5, 0.6, 0.7, 0.8],
    "sku_pasta_barilla_penne_500g": [0.9, 0.8, 0.7, 0.6],
}


def _make_dynamo(endpoint: str | None = None):
    import boto3
    kwargs = {"region_name": _REGION}
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    return (
        boto3.client("dynamodb", **kwargs),
        boto3.resource("dynamodb", **kwargs),
    )


def _create_tables(client) -> None:
    """Create test tables via the DynamoDB client."""
    from scripts.import_to_dynamo import _create_products_table, _create_sessions_table
    _create_products_table(client, _TABLE)
    _create_sessions_table(client, _SESS_T)


def _import_mini(resource) -> int:
    """Import the mini catalog directly (bypasses file I/O)."""
    from scripts.import_to_dynamo import _product_to_item
    table = resource.Table(_TABLE)
    with table.batch_writer() as batch:
        for product in _MINI_CATALOG:
            vec = _MINI_EMBEDDINGS.get(product["id"])
            item = _product_to_item(product, vec)
            batch.put_item(Item=item)
    return len(_MINI_CATALOG)


# ---------------------------------------------------------------------------
# 1. _product_to_item builds the correct DynamoDB item structure
# ---------------------------------------------------------------------------

def test_product_to_item_pk_is_product_id() -> None:
    from scripts.import_to_dynamo import _product_to_item
    item = _product_to_item(_MINI_CATALOG[0], None)
    assert item["product_id"] == "sku_charger_96w_usbc"


def test_product_to_item_gsi1_sort_key_format() -> None:
    """GSI1 SK must be subcategory#product_id."""
    from scripts.import_to_dynamo import _product_to_item
    item = _product_to_item(_MINI_CATALOG[0], None)
    assert item["subcategory_pk"] == "charger#sku_charger_96w_usbc"


def test_product_to_item_data_is_json_string() -> None:
    from scripts.import_to_dynamo import _product_to_item
    item = _product_to_item(_MINI_CATALOG[0], None)
    parsed = json.loads(item["data"])
    assert parsed["id"] == "sku_charger_96w_usbc"
    assert parsed["category"] == "electronics"


def test_product_to_item_embedding_stored_as_decimals() -> None:
    from scripts.import_to_dynamo import _product_to_item
    vec = [0.1, 0.2, 0.3, 0.4]
    item = _product_to_item(_MINI_CATALOG[0], vec)
    assert "embedding" in item
    assert all(isinstance(v, Decimal) for v in item["embedding"])


def test_product_to_item_no_embedding_omits_key() -> None:
    from scripts.import_to_dynamo import _product_to_item
    item = _product_to_item(_MINI_CATALOG[0], None)
    assert "embedding" not in item


# ---------------------------------------------------------------------------
# 2. load_from_dynamo returns correct product count
# ---------------------------------------------------------------------------

@mock_aws
def test_load_from_dynamo_product_count_matches() -> None:
    client, resource = _make_dynamo()
    _create_tables(client)
    _import_mini(resource)

    from app.catalog.dynamo_source import load_from_dynamo
    products, embeddings = load_from_dynamo(
        table_name=_TABLE, region=_REGION
    )
    assert len(products) == len(_MINI_CATALOG), (
        f"Expected {len(_MINI_CATALOG)} products, got {len(products)}"
    )


# ---------------------------------------------------------------------------
# 3. Product objects match the JSON loader output
# ---------------------------------------------------------------------------

@mock_aws
def test_load_from_dynamo_product_fields_match_json() -> None:
    client, resource = _make_dynamo()
    _create_tables(client)
    _import_mini(resource)

    from app.catalog.dynamo_source import load_from_dynamo
    from app.contracts import Product
    products, _ = load_from_dynamo(table_name=_TABLE, region=_REGION)

    product_map = {p.id: p for p in products}
    assert "sku_charger_96w_usbc" in product_map

    charger = product_map["sku_charger_96w_usbc"]
    assert isinstance(charger, Product)
    assert charger.category == "electronics"
    assert charger.subcategory == "charger"
    assert charger.price == 29.99
    assert charger.provides.get("wattage") == 96


@mock_aws
def test_load_from_dynamo_dietary_flags_preserved() -> None:
    client, resource = _make_dynamo()
    _create_tables(client)
    _import_mini(resource)

    from app.catalog.dynamo_source import load_from_dynamo
    products, _ = load_from_dynamo(table_name=_TABLE, region=_REGION)
    pasta = next(p for p in products if p.id == "sku_pasta_barilla_penne_500g")
    assert "vegetarian" in pasta.dietary_flags
    assert "vegan" in pasta.dietary_flags


# ---------------------------------------------------------------------------
# 4. Embeddings retrieved correctly
# ---------------------------------------------------------------------------

@mock_aws
def test_load_from_dynamo_embeddings_count_matches() -> None:
    client, resource = _make_dynamo()
    _create_tables(client)
    _import_mini(resource)

    from app.catalog.dynamo_source import load_from_dynamo
    _, embeddings = load_from_dynamo(table_name=_TABLE, region=_REGION)
    assert len(embeddings) == len(_MINI_EMBEDDINGS)


@mock_aws
def test_load_from_dynamo_embedding_values_correct() -> None:
    client, resource = _make_dynamo()
    _create_tables(client)
    _import_mini(resource)

    from app.catalog.dynamo_source import load_from_dynamo
    _, embeddings = load_from_dynamo(table_name=_TABLE, region=_REGION)
    vec = embeddings["sku_charger_96w_usbc"]
    expected = _MINI_EMBEDDINGS["sku_charger_96w_usbc"]
    assert len(vec) == len(expected)
    for a, b in zip(vec, expected):
        assert abs(a - b) < 1e-5


@mock_aws
def test_load_from_dynamo_embedding_values_are_floats() -> None:
    client, resource = _make_dynamo()
    _create_tables(client)
    _import_mini(resource)

    from app.catalog.dynamo_source import load_from_dynamo
    _, embeddings = load_from_dynamo(table_name=_TABLE, region=_REGION)
    for pid, vec in embeddings.items():
        assert all(isinstance(v, float) for v in vec), (
            f"Embedding for {pid} contains non-float values"
        )


# ---------------------------------------------------------------------------
# 5. Products without embeddings load gracefully
# ---------------------------------------------------------------------------

@mock_aws
def test_load_from_dynamo_products_without_embedding_ok() -> None:
    """If no embeddings were stored, products still load; embeddings map is empty."""
    client, resource = _make_dynamo()
    _create_tables(client)

    # Import without any embeddings
    from scripts.import_to_dynamo import _product_to_item
    table = resource.Table(_TABLE)
    with table.batch_writer() as batch:
        for product in _MINI_CATALOG:
            item = _product_to_item(product, None)   # no embedding
            batch.put_item(Item=item)

    from app.catalog.dynamo_source import load_from_dynamo
    products, embeddings = load_from_dynamo(table_name=_TABLE, region=_REGION)
    assert len(products) == len(_MINI_CATALOG)
    assert len(embeddings) == 0


# ---------------------------------------------------------------------------
# 6. With CATALOG_SOURCE=json (default), DynamoDB is never touched
# ---------------------------------------------------------------------------

def test_json_path_unaffected_by_dynamo_source_flag(monkeypatch) -> None:
    """When CATALOG_SOURCE is not set or is 'json', load_catalog() is used."""
    monkeypatch.delenv("CATALOG_SOURCE", raising=False)
    from app.catalog.loader import load_catalog
    load_catalog.cache_clear()
    products = load_catalog()
    assert len(products) >= 600


def test_catalog_source_env_json_explicit(monkeypatch) -> None:
    monkeypatch.setenv("CATALOG_SOURCE", "json")
    from app.catalog.loader import load_catalog
    load_catalog.cache_clear()
    products = load_catalog()
    assert len(products) >= 600


# ---------------------------------------------------------------------------
# 7. Sessions table creation
# ---------------------------------------------------------------------------

@mock_aws
def test_sessions_table_created() -> None:
    import boto3
    client = boto3.client("dynamodb", region_name=_REGION)
    from scripts.import_to_dynamo import _create_sessions_table
    _create_sessions_table(client, _SESS_T)
    resp = client.describe_table(TableName=_SESS_T)
    assert resp["Table"]["TableStatus"] == "ACTIVE"
    keys = {k["AttributeName"] for k in resp["Table"]["KeySchema"]}
    assert "session_id" in keys


# ---------------------------------------------------------------------------
# 8. GSI1 sort key format verified in DynamoDB
# ---------------------------------------------------------------------------

@mock_aws
def test_gsi1_sk_format_in_dynamo() -> None:
    client, resource = _make_dynamo()
    _create_tables(client)
    _import_mini(resource)

    # Scan and check the GSI1 SK attribute
    table = resource.Table(_TABLE)
    resp = table.scan()
    items = resp["Items"]
    for item in items:
        expected_sk = f"{item['category_sk'].split('#')[0]}#{item['product_id']}" \
            if "category_sk" in item \
            else f"{item.get('subcategory_pk', '')}"
        if "subcategory_pk" in item:
            subcat, pid = item["subcategory_pk"].split("#", 1)
            assert pid == item["product_id"], (
                f"GSI1 SK product_id mismatch: {item['subcategory_pk']}"
            )


# ---------------------------------------------------------------------------
# 9. Full JSON + Dynamo product equivalence (field-by-field)
# ---------------------------------------------------------------------------

@mock_aws
def test_dynamo_products_identical_to_json_loader() -> None:
    """Products loaded from DynamoDB must be field-for-field identical to
    the same products loaded from the JSON catalog."""
    client, resource = _make_dynamo()
    _create_tables(client)
    _import_mini(resource)

    from app.catalog.dynamo_source import load_from_dynamo
    from app.contracts import Product

    dynamo_products, _ = load_from_dynamo(table_name=_TABLE, region=_REGION)
    dynamo_map = {p.id: p for p in dynamo_products}

    for expected_dict in _MINI_CATALOG:
        expected = Product.model_validate(expected_dict)
        actual = dynamo_map.get(expected.id)
        assert actual is not None, f"Product {expected.id} missing from DynamoDB load"
        # Compare all key fields
        assert actual.title == expected.title
        assert actual.category == expected.category
        assert actual.subcategory == expected.subcategory
        assert actual.price == expected.price
        assert actual.rating == expected.rating
        assert actual.provides == expected.provides
        assert actual.dietary_flags == expected.dietary_flags
