"""tests/test_catalog.py — verify that the seed catalog and templates load correctly.

Checks:
 - catalog parses without validation errors
 - the compatible 96W charger exists and its wattage is ≥ device min_wattage
 - the intentionally-incompatible 60W charger exists and its wattage is < device min_wattage
 - the pasta recipe template loads with the expected slots
"""

from app.catalog.loader import load_catalog, load_templates
from app.contracts import Product


# ---------------------------------------------------------------------------
# Catalog load tests
# ---------------------------------------------------------------------------

def test_catalog_loads_without_error() -> None:
    products = load_catalog()
    assert len(products) >= 20, "Seed catalog must have at least 20 items"
    assert all(isinstance(p, Product) for p in products)


def test_charger_compatible_96w_exists() -> None:
    """The 96W USB-C charger must be present and satisfy the device's requirement."""
    products = load_catalog()
    charger = next(
        (p for p in products if p.id == "sku_charger_96w_usbc"), None
    )
    assert charger is not None, "96W USB-C charger (sku_charger_96w_usbc) not found in catalog"
    assert charger.provides.get("connector") == "USB-C"
    assert charger.provides.get("wattage") == 96
    assert charger.availability == "in_stock"


def test_charger_incompatible_60w_exists_and_is_below_min_wattage() -> None:
    """The 60W charger must exist AND its wattage must be strictly below the device's
    min_wattage (96W) so the engine's hard filter can exclude it deterministically."""
    products = load_catalog()

    # Locate the device to confirm its requirement
    device = next(
        (p for p in products if p.id == "sku_device_mbp14"), None
    )
    assert device is not None, "Device row (sku_device_mbp14) not found in catalog"
    min_wattage: int = device.requires["min_wattage"]

    # Locate the intentionally-incompatible charger
    bad_charger = next(
        (p for p in products if p.id == "sku_charger_60w_usbc"), None
    )
    assert bad_charger is not None, "60W charger (sku_charger_60w_usbc) not found in catalog"
    assert bad_charger.provides.get("connector") == "USB-C"

    bad_wattage: int = bad_charger.provides["wattage"]
    assert bad_wattage < min_wattage, (
        f"60W charger wattage ({bad_wattage}W) must be strictly less than "
        f"device min_wattage ({min_wattage}W) — it is the intentionally-incompatible item"
    )


def test_pasta_items_exist() -> None:
    """At least one pasta item and one canned-tomato sauce must be present."""
    products = load_catalog()
    pastas = [p for p in products if p.subcategory == "pasta"]
    sauces = [p for p in products if p.subcategory == "canned_tomato"]
    assert len(pastas) >= 1, "No pasta items found in catalog"
    assert len(sauces) >= 1, "No canned_tomato items found in catalog"


# ---------------------------------------------------------------------------
# Template load tests
# ---------------------------------------------------------------------------

def test_templates_load_without_error() -> None:
    templates = load_templates()
    assert len(templates) >= 2, "templates.json must contain at least 2 templates"


def test_pasta_pomodoro_template_has_correct_slots() -> None:
    """recipe_pasta_pomodoro must have pasta + sauce as required slots and
    cheese as optional with a vegan dietary substitution."""
    templates = load_templates()
    tmpl = next(
        (t for t in templates if t.template_id == "recipe_pasta_pomodoro"), None
    )
    assert tmpl is not None, "recipe_pasta_pomodoro template not found"
    assert tmpl.type == "recipe"
    assert tmpl.servings_base == 2

    slot_map = {s.role: s for s in tmpl.slots}

    assert "pasta" in slot_map, "pasta slot missing"
    assert slot_map["pasta"].required is True

    assert "sauce" in slot_map, "sauce slot missing"
    assert slot_map["sauce"].required is True

    assert "cheese" in slot_map, "cheese slot missing"
    assert slot_map["cheese"].required is False
    assert slot_map["cheese"].dietary_substitutions.get("vegan") == "vegan_cheese"


def test_single_item_template_exists() -> None:
    templates = load_templates()
    single = next((t for t in templates if t.template_id == "single_item"), None)
    assert single is not None, "single_item template not found"
    assert single.type == "single_item"
    assert len(single.slots) == 1
    assert single.slots[0].required is True


# ---------------------------------------------------------------------------
# Loader returns same object on repeated calls (lru_cache sanity check)
# ---------------------------------------------------------------------------

def test_catalog_loader_is_cached() -> None:
    """load_catalog() must return the identical list object on repeated calls."""
    assert load_catalog() is load_catalog()


def test_templates_loader_is_cached() -> None:
    assert load_templates() is load_templates()
