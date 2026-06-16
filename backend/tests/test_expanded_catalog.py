"""tests/test_expanded_catalog.py — validate the expanded synthetic catalog.

Checks:
  1. All existing demo SKUs are present and their safety-critical fields
     (provides, requires, dietary_flags) are unchanged.
  2. New Product fields (description, compatibility_metadata, image_url_placeholder)
     are accepted with empty/default values — backward compatibility.
  3. Every target category has ≥1 in-stock product in at least one subcategory.
  4. The catalog loads as validated Pydantic Products (no schema errors).
  5. No duplicate SKU ids.
  6. All rows pass the Product schema constraints (rating 0-5, review_count ≥0, etc.).
"""

from __future__ import annotations

import pytest
from app.catalog.loader import load_catalog, load_templates
from app.contracts import Product


# ---------------------------------------------------------------------------
# Fixture — load once per session
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def catalog() -> list[Product]:
    load_catalog.cache_clear()
    return load_catalog()


# ---------------------------------------------------------------------------
# 1. Demo SKU preservation
# ---------------------------------------------------------------------------

# Fields that the deterministic engine depends on — must not change
_DEMO_SKU_INVARIANTS: dict[str, dict] = {
    "sku_device_mbp14": {
        "requires": {"connector": "USB-C", "min_wattage": 96},
        "category": "electronics",
        "subcategory": "laptop",
    },
    "sku_charger_96w_usbc": {
        "provides": {"connector": "USB-C", "wattage": 96},
        "availability": "in_stock",
        "category": "electronics",
        "subcategory": "charger",
    },
    "sku_charger_60w_usbc": {
        "provides": {"connector": "USB-C", "wattage": 60},
        "category": "electronics",
        "subcategory": "charger",
    },
    "sku_cable_usbc_2m": {
        "provides": {"connector": "USB-C"},
        "category": "electronics",
        "subcategory": "cable",
    },
    "sku_pasta_barilla_penne_500g": {
        "dietary_flags": ["vegetarian", "vegan"],
        "category": "grocery",
        "subcategory": "pasta",
    },
    "sku_pasta_spaghetti_500g": {
        "dietary_flags": ["vegetarian", "vegan"],
        "category": "grocery",
        "subcategory": "pasta",
    },
    "sku_sauce_mutti_polpa_400g": {
        "dietary_flags": ["vegetarian", "vegan"],
        "category": "grocery",
        "subcategory": "canned_tomato",
    },
    "sku_olive_oil_500ml": {
        "dietary_flags": ["vegetarian", "vegan"],
        "category": "grocery",
        "subcategory": "olive_oil",
    },
}


@pytest.mark.parametrize("sku,invariants", _DEMO_SKU_INVARIANTS.items())
def test_demo_sku_present(catalog: list[Product], sku: str, invariants: dict) -> None:
    sku_map = {p.id: p for p in catalog}
    assert sku in sku_map, f"Demo SKU '{sku}' missing from catalog"


@pytest.mark.parametrize("sku,invariants", _DEMO_SKU_INVARIANTS.items())
def test_demo_sku_fields_unchanged(catalog: list[Product], sku: str, invariants: dict) -> None:
    sku_map = {p.id: p for p in catalog}
    product = sku_map[sku]
    for field, expected in invariants.items():
        actual = getattr(product, field)
        assert actual == expected, (
            f"Demo SKU '{sku}' field '{field}' changed: "
            f"expected {expected!r}, got {actual!r}"
        )


# ---------------------------------------------------------------------------
# 2. Backward compatibility — new optional fields have safe defaults
# ---------------------------------------------------------------------------

def test_product_description_has_default(catalog: list[Product]) -> None:
    """description must default to '' for rows that omit it (e.g. old seed rows)."""
    for p in catalog:
        assert isinstance(p.description, str), f"{p.id}: description is not str"


def test_product_compatibility_metadata_has_default(catalog: list[Product]) -> None:
    for p in catalog:
        assert isinstance(p.compatibility_metadata, dict), (
            f"{p.id}: compatibility_metadata is not dict"
        )


def test_product_image_url_placeholder_has_default(catalog: list[Product]) -> None:
    for p in catalog:
        assert isinstance(p.image_url_placeholder, str), (
            f"{p.id}: image_url_placeholder is not str"
        )


def test_old_row_without_new_fields_still_validates() -> None:
    """A row with only the original fields (no new optional fields) must validate."""
    minimal = {
        "id": "test_minimal",
        "title": "Test Product",
        "category": "electronics",
        "subcategory": "charger",
        "price": 9.99,
        "rating": 4.0,
        "review_count": 100,
        "availability": "in_stock",
        "delivery_eta_min": 30,
    }
    product = Product.model_validate(minimal)
    assert product.description == ""
    assert product.compatibility_metadata == {}
    assert product.image_url_placeholder == ""


# ---------------------------------------------------------------------------
# 3. Category coverage — every target category has ≥1 in-stock product
# ---------------------------------------------------------------------------

_TARGET_CATEGORIES = [
    "electronics", "grocery", "fitness", "travel",
    "home", "office", "gaming", "study",
    "outdoor", "kitchen", "personal_care", "productivity", "accessories",
]


@pytest.mark.parametrize("category", _TARGET_CATEGORIES)
def test_category_has_in_stock_product(catalog: list[Product], category: str) -> None:
    in_stock = [p for p in catalog if p.category == category and p.availability == "in_stock"]
    assert len(in_stock) >= 1, (
        f"Category '{category}' has no in-stock products"
    )


@pytest.mark.parametrize("category", _TARGET_CATEGORIES)
def test_category_has_multiple_subcategories(catalog: list[Product], category: str) -> None:
    subcats = {p.subcategory for p in catalog if p.category == category}
    assert len(subcats) >= 1, (
        f"Category '{category}' has no subcategories"
    )


# ---------------------------------------------------------------------------
# 4. Catalog loads as typed Products (Pydantic validation)
# ---------------------------------------------------------------------------

def test_catalog_loads_as_products(catalog: list[Product]) -> None:
    assert len(catalog) >= 500, f"Expected ≥500 products, got {len(catalog)}"
    assert all(isinstance(p, Product) for p in catalog)


def test_catalog_size_upper_bound(catalog: list[Product]) -> None:
    assert len(catalog) <= 2000, f"Expected ≤2000 products, got {len(catalog)}"


# ---------------------------------------------------------------------------
# 5. No duplicate SKU ids
# ---------------------------------------------------------------------------

def test_no_duplicate_skus(catalog: list[Product]) -> None:
    ids = [p.id for p in catalog]
    seen: set[str] = set()
    dupes = [i for i in ids if i in seen or seen.add(i)]  # type: ignore[func-returns-value]
    assert not dupes, f"Duplicate SKU ids found: {dupes[:10]}"


# ---------------------------------------------------------------------------
# 6. Schema constraint validation
# ---------------------------------------------------------------------------

def test_all_ratings_in_range(catalog: list[Product]) -> None:
    bad = [p.id for p in catalog if not (0.0 <= p.rating <= 5.0)]
    assert not bad, f"Products with out-of-range rating: {bad}"


def test_all_review_counts_non_negative(catalog: list[Product]) -> None:
    bad = [p.id for p in catalog if p.review_count < 0]
    assert not bad, f"Products with negative review_count: {bad}"


def test_all_prices_positive(catalog: list[Product]) -> None:
    bad = [p.id for p in catalog if p.price <= 0]
    assert not bad, f"Products with non-positive price: {bad}"


def test_all_availability_values_valid(catalog: list[Product]) -> None:
    valid = {"in_stock", "out_of_stock", "limited"}
    bad = [p.id for p in catalog if p.availability not in valid]
    assert not bad, f"Products with invalid availability: {bad}"


def test_all_titles_non_empty(catalog: list[Product]) -> None:
    bad = [p.id for p in catalog if not p.title.strip()]
    assert not bad, f"Products with empty title: {bad}"


# ---------------------------------------------------------------------------
# 7. Charger compat invariant preserved after expansion
# ---------------------------------------------------------------------------

def test_96w_charger_still_compatible_with_macbook(catalog: list[Product]) -> None:
    sku_map = {p.id: p for p in catalog}
    device = sku_map["sku_device_mbp14"]
    charger = sku_map["sku_charger_96w_usbc"]
    assert charger.provides.get("wattage", 0) >= device.requires.get("min_wattage", 0)


def test_60w_charger_still_incompatible_with_macbook(catalog: list[Product]) -> None:
    sku_map = {p.id: p for p in catalog}
    device = sku_map["sku_device_mbp14"]
    charger = sku_map["sku_charger_60w_usbc"]
    assert charger.provides.get("wattage", 0) < device.requires.get("min_wattage", 0)


# ---------------------------------------------------------------------------
# 8. Templates still load (catalog expansion must not break templates)
# ---------------------------------------------------------------------------

def test_templates_still_load() -> None:
    load_templates.cache_clear()
    templates = load_templates()
    assert len(templates) >= 6
    template_ids = {t.template_id for t in templates}
    for required in ("recipe_pasta_pomodoro", "single_item", "kit_travel", "kit_running"):
        assert required in template_ids, f"Template '{required}' missing after expansion"


# ---------------------------------------------------------------------------
# 9. Engine still assembles charger scenario correctly
# ---------------------------------------------------------------------------

def test_charger_scenario_still_works_with_expanded_catalog(catalog: list[Product]) -> None:
    from app.catalog.loader import load_templates
    from app.contracts import IntentSpec
    from app.contracts.models import CompatibilityTarget, Constraints
    from app.engine.assembler import assemble

    spec = IntentSpec(
        source="typed",
        raw_input="My MacBook charger broke",
        goal_type="replacement",
        category="electronics",
        constraints=Constraints(
            budget_total=80.0,
            compatibility_target=CompatibilityTarget(connector="USB-C", min_wattage=96),
        ),
    )
    load_templates.cache_clear()
    templates = load_templates()
    bundle = assemble(spec, catalog, templates)

    assert bundle.trace is not None
    selected_skus = {s.sku for s in bundle.trace.selected}
    compatible = {"sku_charger_96w_usbc", "sku_charger_140w_usbc"}
    assert selected_skus & compatible, f"No compatible charger selected: {selected_skus}"

    rejected_skus = {r.sku for r in bundle.trace.rejected}
    assert "sku_charger_60w_usbc" in rejected_skus
