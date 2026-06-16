"""tests/test_embedding_input.py — verify the richer embedding input format.

Tests cover:
  1. title is always present
  2. description is included when non-empty
  3. category is included
  4. subcategory is included
  5. tags are included when non-empty
  6. dietary flags are included when non-empty
  7. scalar attributes are included when present
  8. None / list / dict attribute values are skipped
  9. Real catalog products produce non-sparse text after enrichment
 10. Pasta products have more shared text than pasta↔charger (qualitative)
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.build_embeddings import build_embedding_input


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _p(**kwargs) -> dict:
    """Build a minimal product dict with safe defaults."""
    return {
        "id": "test",
        "title": kwargs.get("title", "Test Product"),
        "description": kwargs.get("description", ""),
        "category": kwargs.get("category", "grocery"),
        "subcategory": kwargs.get("subcategory", "pasta"),
        "tags": kwargs.get("tags", []),
        "dietary_flags": kwargs.get("dietary_flags", []),
        "attributes": kwargs.get("attributes", {}),
    }


# ---------------------------------------------------------------------------
# 1. Title always present
# ---------------------------------------------------------------------------

def test_title_always_present() -> None:
    text = build_embedding_input(_p(title="Barilla Penne 500g"))
    assert "Barilla Penne 500g" in text


# ---------------------------------------------------------------------------
# 2. Description included when non-empty
# ---------------------------------------------------------------------------

def test_description_included_when_non_empty() -> None:
    text = build_embedding_input(_p(description="A rich, flavourful Italian pasta."))
    assert "A rich, flavourful Italian pasta." in text


def test_description_omitted_when_empty() -> None:
    text = build_embedding_input(_p(description=""))
    # No double-period from empty description
    assert ".." not in text.replace(". .", "")


# ---------------------------------------------------------------------------
# 3. Category included
# ---------------------------------------------------------------------------

def test_category_is_included() -> None:
    text = build_embedding_input(_p(category="grocery"))
    assert "category: grocery" in text


def test_category_electronics_included() -> None:
    text = build_embedding_input(_p(category="electronics", subcategory="charger"))
    assert "category: electronics" in text


# ---------------------------------------------------------------------------
# 4. Subcategory included
# ---------------------------------------------------------------------------

def test_subcategory_is_included() -> None:
    text = build_embedding_input(_p(subcategory="pasta"))
    assert "subcategory: pasta" in text


# ---------------------------------------------------------------------------
# 5. Tags included when non-empty
# ---------------------------------------------------------------------------

def test_tags_included_when_non_empty() -> None:
    text = build_embedding_input(_p(tags=["pasta", "dinner", "italian"]))
    assert "tags:" in text
    assert "pasta" in text
    assert "italian" in text


def test_tags_omitted_when_empty() -> None:
    text = build_embedding_input(_p(tags=[]))
    assert "tags:" not in text


# ---------------------------------------------------------------------------
# 6. Dietary flags included when non-empty
# ---------------------------------------------------------------------------

def test_dietary_included_when_non_empty() -> None:
    text = build_embedding_input(_p(dietary_flags=["vegetarian", "vegan"]))
    assert "dietary:" in text
    assert "vegetarian" in text
    assert "vegan" in text


def test_dietary_omitted_when_empty() -> None:
    text = build_embedding_input(_p(dietary_flags=[]))
    assert "dietary:" not in text


# ---------------------------------------------------------------------------
# 7. Scalar attributes included
# ---------------------------------------------------------------------------

def test_scalar_attributes_included() -> None:
    text = build_embedding_input(_p(attributes={"weight_g": 500, "shape": "penne"}))
    assert "attributes:" in text
    assert "weight_g: 500" in text
    assert "shape: penne" in text


# ---------------------------------------------------------------------------
# 8. None / list / dict attribute values are skipped
# ---------------------------------------------------------------------------

def test_none_attribute_value_skipped() -> None:
    text = build_embedding_input(_p(attributes={"connector": None, "wattage": 96}))
    assert "connector" not in text   # None skipped
    assert "wattage: 96" in text     # scalar kept


def test_dict_attribute_value_skipped() -> None:
    text = build_embedding_input(_p(attributes={"nested": {"a": 1}, "weight_g": 200}))
    assert "nested" not in text
    assert "weight_g: 200" in text


def test_list_attribute_value_skipped() -> None:
    text = build_embedding_input(_p(attributes={"sizes": [1, 2, 3], "weight_g": 100}))
    assert "sizes" not in text
    assert "weight_g: 100" in text


def test_all_none_attributes_produces_no_attributes_clause() -> None:
    text = build_embedding_input(_p(attributes={"x": None, "y": None}))
    assert "attributes:" not in text


# ---------------------------------------------------------------------------
# 9. Real catalog — no empty descriptions after enrichment
# ---------------------------------------------------------------------------

def test_all_catalog_products_have_non_empty_description() -> None:
    from app.catalog.loader import load_catalog
    load_catalog.cache_clear()
    catalog = load_catalog()
    empty = [p.id for p in catalog if not p.description.strip()]
    assert not empty, f"{len(empty)} products still have empty descriptions: {empty[:5]}"


def test_all_catalog_products_produce_rich_embedding_text() -> None:
    """Every product's embedding text must include title, category, subcategory."""
    from app.catalog.loader import load_catalog
    load_catalog.cache_clear()
    catalog = load_catalog()
    for product in catalog:
        text = build_embedding_input(product.model_dump())
        assert product.title in text, f"{product.id}: title missing from embedding text"
        assert f"category: {product.category}" in text, f"{product.id}: category missing"
        assert f"subcategory: {product.subcategory}" in text, f"{product.id}: subcategory missing"


# ---------------------------------------------------------------------------
# 10. Pasta products share more text tokens than pasta↔charger
# ---------------------------------------------------------------------------

def test_pasta_products_share_more_tokens_than_pasta_and_charger() -> None:
    """Qualitative test: two pasta products should share more content words
    than a pasta product and a charger product."""
    pasta1 = _p(
        title="Barilla Penne 500g",
        description="Dry penne pasta from durum wheat semolina for Italian sauces.",
        category="grocery", subcategory="pasta",
        tags=["pasta", "dinner", "italian"],
        dietary_flags=["vegetarian", "vegan"],
        attributes={"weight_g": 500},
    )
    pasta2 = _p(
        title="De Cecco Spaghetti 500g",
        description="Dry spaghetti pasta from durum wheat semolina for Italian sauces.",
        category="grocery", subcategory="pasta",
        tags=["pasta", "dinner", "italian"],
        dietary_flags=["vegetarian", "vegan"],
        attributes={"weight_g": 500},
    )
    charger = _p(
        title="Anker 96W USB-C GaN Charger",
        description="Compact wall charger delivering 96W via USB-C for laptops.",
        category="electronics", subcategory="charger",
        tags=["charger", "usb-c", "laptop"],
        dietary_flags=[],
        attributes={"form_factor": "wall_plug"},
    )

    def token_set(text: str) -> set[str]:
        return {w.lower().strip(".,;:") for w in text.split() if len(w) > 3}

    t1 = token_set(build_embedding_input(pasta1))
    t2 = token_set(build_embedding_input(pasta2))
    tc = token_set(build_embedding_input(charger))

    shared_pasta = len(t1 & t2)
    shared_charger = len(t1 & tc)

    assert shared_pasta > shared_charger, (
        f"Pasta↔pasta shared tokens ({shared_pasta}) should be > "
        f"pasta↔charger shared tokens ({shared_charger})"
    )


# ---------------------------------------------------------------------------
# 11. Specific demo SKUs produce expected content
# ---------------------------------------------------------------------------

def test_charger_embedding_text_mentions_wattage() -> None:
    from app.catalog.loader import load_catalog
    load_catalog.cache_clear()
    catalog = load_catalog()
    charger = next(p for p in catalog if p.id == "sku_charger_96w_usbc")
    text = build_embedding_input(charger.model_dump())
    # Wattage should appear either from description or attributes
    assert "96" in text


def test_pasta_embedding_text_mentions_dietary_flags() -> None:
    from app.catalog.loader import load_catalog
    load_catalog.cache_clear()
    catalog = load_catalog()
    pasta = next(p for p in catalog if p.id == "sku_pasta_barilla_penne_500g")
    text = build_embedding_input(pasta.model_dump())
    assert "vegetarian" in text
    assert "vegan" in text
