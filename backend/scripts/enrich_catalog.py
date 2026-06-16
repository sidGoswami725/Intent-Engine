"""scripts/enrich_catalog.py — back-fill semantic descriptions for seed catalog products.

Run from the project root:
    python scripts/enrich_catalog.py [--dry-run]

Writes enriched descriptions into app/catalog/catalog.json.
Only products with empty description fields are modified.
All other fields (id, provides, requires, dietary_flags, …) are left verbatim.

After running this script:
1. Delete app/catalog/embeddings.json  (stale embeddings from pre-enrichment run)
2. Run:  python scripts/build_embeddings.py --provider bedrock
3. Restart the API server (index rebuilds automatically at startup)

Do NOT modify:
  - assembler / scoring / ranking / DecisionTrace  (deterministic engine)
  - provides / requires fields            (compatibility logic depends on these)
  - dietary_flags                         (hard filters depend on these)
  - product ids                           (embedding map keys must stay stable)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

_CATALOG_PATH = _ROOT / "app" / "catalog" / "catalog.json"

# ---------------------------------------------------------------------------
# Description templates by (category, subcategory)
# Each value is a callable that receives the product dict and returns a string.
# Keep descriptions factual, keyword-rich, and ≤ 2 sentences.
# ---------------------------------------------------------------------------

def _desc(template: str):
    """Return a lambda that fills a static template (no product-specific data)."""
    return lambda p: template


def _title_desc(suffix: str):
    """Return a lambda that prepends the product title to a suffix sentence."""
    return lambda p: f"{p['title']}. {suffix}"


_TEMPLATES: dict[tuple[str, str], object] = {
    # ------------------------------------------------------------------
    # ELECTRONICS
    # ------------------------------------------------------------------
    ("electronics", "laptop"): lambda p: (
        f"{p['title']}. High-performance laptop designed for professional and creative work, "
        f"featuring a {p['attributes'].get('chip', 'Apple Silicon')} chip and USB-C connectivity."
    ),
    ("electronics", "tablet"): lambda p: (
        f"{p['title']}. Versatile tablet with a large display, Apple Silicon chip, and USB-C port, "
        f"suitable for productivity, drawing, and media consumption."
    ),
    ("electronics", "charger"): lambda p: (
        f"{p['title']}. Compact wall charger delivering "
        f"{p.get('provides', {}).get('wattage', '?')}W via USB-C, "
        f"compatible with laptops, tablets, and smartphones."
    ),
    ("electronics", "cable"): lambda p: (
        f"{p['title']}. Durable USB-C cable for fast charging and data transfer, "
        f"{p['attributes'].get('length_m', 1)}m long with braided construction."
    ),
    ("electronics", "power_bank"): lambda p: (
        f"{p['title']}. Portable battery pack with "
        f"{p['attributes'].get('capacity_mah', '?')}mAh capacity, "
        f"USB-C output for charging phones, tablets, and laptops on the go."
    ),
    ("electronics", "earphones"): _desc(
        "In-ear or over-ear headphones for music, calls, and entertainment, "
        "offering clear audio with a comfortable fit for daily use."
    ),
    ("electronics", "screen_protector"): _desc(
        "Tempered glass screen protector for laptops and tablets, providing scratch "
        "resistance and anti-fingerprint coating without affecting touch sensitivity."
    ),
    ("electronics", "laptop_bag"): _desc(
        "Padded laptop sleeve or bag offering drop protection and a slim profile, "
        "ideal for commuting and travel with a 13–15 inch device."
    ),
    ("electronics", "mouse"): _desc(
        "Wireless or wired ergonomic mouse for comfortable desktop and laptop use, "
        "with precise optical tracking and programmable buttons."
    ),
    ("electronics", "keyboard"): _desc(
        "Compact wireless or Bluetooth keyboard for desktop and multi-device setups, "
        "with quiet keys and long battery life."
    ),
    ("electronics", "stand"): _desc(
        "Adjustable phone or tablet stand for desk use, providing hands-free viewing "
        "at a comfortable angle during video calls and media playback."
    ),
    ("electronics", "usb_hub"): lambda p: (
        f"{p['title']}. USB hub expanding connectivity with "
        f"{p['attributes'].get('ports', 4)} USB 3.0 ports, ideal for laptops with limited ports."
    ),
    # ------------------------------------------------------------------
    # GROCERY
    # ------------------------------------------------------------------
    ("grocery", "pasta"): lambda p: (
        f"Dry {p['attributes'].get('shape', 'pasta')} pasta made from premium durum wheat semolina. "
        f"Ideal for tomato-based sauces, pesto, and baked pasta dishes. "
        f"Suitable for vegetarian and vegan diets."
    ),
    ("grocery", "canned_tomato"): _desc(
        "Canned or tinned tomatoes, finely chopped or pureed, made from ripe sun-grown tomatoes. "
        "Essential ingredient for pasta sauces, soups, stews, and pizza bases."
    ),
    ("grocery", "cheese"): lambda p: (
        f"{p['attributes'].get('type', 'Italian').capitalize()} cheese ideal for grating over pasta, "
        f"risotto, and salads. Rich flavour with a firm texture. "
        f"{'Vegetarian-friendly.' if 'vegetarian' in p.get('dietary_flags', []) else ''}"
    ),
    ("grocery", "vegan_cheese"): _desc(
        "Plant-based dairy-free cheese alternative, suitable for vegans and the lactose intolerant. "
        "Melts well and works as a topping for pasta, pizza, and salads."
    ),
    ("grocery", "olive_oil"): _desc(
        "Extra virgin olive oil cold-pressed from ripe olives, with a fruity, peppery flavour. "
        "Used for cooking, dressing salads, and finishing dishes. Vegan and vegetarian friendly."
    ),
    ("grocery", "garlic"): _desc(
        "Fresh garlic bulbs or paste used as an aromatic base in Italian, Asian, and Mediterranean cooking. "
        "Adds depth of flavour to sauces, stir-fries, and roasted vegetables."
    ),
    ("grocery", "salt"): _desc(
        "Sea salt flakes or fine table salt used for seasoning during cooking and at the table. "
        "Essential pantry staple for all cuisines."
    ),
    ("grocery", "pepper"): _desc(
        "Ground black pepper for seasoning food during cooking and at the table. "
        "Adds heat and aroma to pasta, meats, and vegetables."
    ),
    ("grocery", "herb"): _desc(
        "Fresh or dried herbs used to add flavour and aroma to Italian and Mediterranean dishes. "
        "Common uses include pasta sauces, salads, and garnishing."
    ),
    ("grocery", "onion"): _desc(
        "Brown or red onions used as a flavour base for soups, sauces, stews, and stir-fries. "
        "Versatile vegetable suitable for all cooking methods."
    ),
    ("grocery", "meat"): _desc(
        "Fresh butcher-quality meat cut for everyday cooking, including pasta bolognese, "
        "curries, and grilled dishes. High in protein."
    ),
    ("grocery", "citrus"): _desc(
        "Fresh citrus fruit used for juice, zest, and flavouring in cooking, baking, and drinks. "
        "High in vitamin C."
    ),
    ("grocery", "pasta_sauce"): _desc(
        "Ready-made pasta sauce in a jar, made from tomatoes and herbs, for quick weeknight dinners. "
        "Suitable for bolognese, arrabbiata, and baked pasta."
    ),
    ("grocery", "stock"): _desc(
        "Vegetable or chicken stock for enriching soups, risottos, stews, and pasta sauces. "
        "Available as powder, liquid concentrate, or bouillon cubes."
    ),
    ("grocery", "spice"): _desc(
        "Ground or whole spice used for seasoning and flavouring a wide range of dishes, "
        "from pasta and curries to roasted vegetables and marinades."
    ),
    ("grocery", "butter"): _desc(
        "Unsalted or salted butter for baking, cooking, and spreading. "
        "Adds richness to sauces, pastries, and vegetables."
    ),
    ("grocery", "eggs"): _desc(
        "Free-range eggs used for baking, breakfast, sauces (carbonara, hollandaise), "
        "and as a protein-rich ingredient in cooking."
    ),
    ("grocery", "milk"): _desc(
        "Fresh dairy or plant-based milk for drinking, cereals, coffee, baking, and cooking. "
        "Available as whole, semi-skimmed, oat, almond, and soy varieties."
    ),
    ("grocery", "rice"): _desc(
        "Long-grain or basmati rice ideal for curries, stir-fries, pilafs, and as a side dish. "
        "Naturally gluten-free and suitable for vegan diets."
    ),
    ("grocery", "legumes"): _desc(
        "Canned or dried chickpeas, lentils, or beans providing plant-based protein and fibre. "
        "Used in curries, soups, salads, and Mediterranean dishes."
    ),
    ("grocery", "vegetable"): _desc(
        "Fresh vegetables for cooking, salads, and side dishes, providing vitamins, minerals, and fibre. "
        "Suitable for vegetarian and vegan diets."
    ),
    ("grocery", "bread"): _desc(
        "Freshly baked or sliced bread for sandwiches, toast, and accompaniments. "
        "Available in sourdough, wholemeal, and white varieties."
    ),
    ("grocery", "chocolate"): _desc(
        "High-quality dark or milk chocolate for snacking, baking, and desserts. "
        "Rich in cocoa with a smooth, indulgent flavour."
    ),
    ("grocery", "water"): _desc(
        "Still or sparkling mineral water for daily hydration. "
        "Zero calories, no additives, suitable for all dietary requirements."
    ),
    ("grocery", "coffee"): _desc(
        "Ground or whole-bean coffee for espresso, filter, and cafetière brewing. "
        "Rich, aromatic flavour ideal for a morning pick-me-up."
    ),
    # ------------------------------------------------------------------
    # FITNESS
    # ------------------------------------------------------------------
    ("fitness", "running_shoes"): _desc(
        "Lightweight running shoes with cushioned midsole and breathable upper, "
        "designed for road running, training, and everyday fitness."
    ),
    ("fitness", "running_socks"): _desc(
        "Moisture-wicking running socks with arch support and cushioned heel, "
        "reducing blisters for long-distance running and training."
    ),
    ("fitness", "running_shorts"): _desc(
        "Lightweight, quick-dry running shorts with inner liner and pocket, "
        "providing freedom of movement for road and trail running."
    ),
    ("fitness", "running_shirt"): _desc(
        "Breathable Dri-FIT running t-shirt with moisture management technology, "
        "keeping you cool and comfortable during training and races."
    ),
    ("fitness", "sports_bra"): _desc(
        "Medium-support sports bra for running and high-intensity training, "
        "providing comfort, coverage, and moisture-wicking performance."
    ),
    ("fitness", "running_jacket"): _desc(
        "Lightweight windproof and water-resistant running jacket with reflective details "
        "for visibility in low-light conditions and variable weather."
    ),
    ("fitness", "running_watch"): _desc(
        "GPS running watch tracking pace, distance, heart rate, and training load, "
        "with smart notifications and long battery life for endurance athletes."
    ),
    ("fitness", "running_belt"): _desc(
        "Waist belt for runners to carry a phone, keys, gels, and cards hands-free "
        "during training runs and races."
    ),
    ("fitness", "water_bottle"): _desc(
        "Insulated stainless steel water bottle keeping drinks cold for 24 hours or hot for 12, "
        "with a leak-proof lid and wide mouth for easy filling."
    ),
    ("fitness", "foam_roller"): _desc(
        "Firm foam roller for post-workout muscle recovery, myofascial release, and improving flexibility. "
        "Reduces soreness after running, cycling, and strength training."
    ),
    ("fitness", "protein_bar"): _desc(
        "High-protein snack bar providing sustained energy and muscle recovery after workouts. "
        "Low in sugar, available in multiple flavours."
    ),
    ("fitness", "energy_gel"): _desc(
        "Isotonic energy gel providing fast-release carbohydrates during endurance running, "
        "cycling, and triathlons. Easy to consume without water."
    ),
    ("fitness", "electrolyte"): _desc(
        "Electrolyte tablets or drink mix for hydration during and after exercise, "
        "replacing sodium, potassium, and magnesium lost through sweat."
    ),
    ("fitness", "anti_chafe"): _desc(
        "Anti-chafe balm or stick applied to skin before running or cycling to prevent "
        "friction, blisters, and irritation on long-distance efforts."
    ),
    ("fitness", "headband"): _desc(
        "Moisture-wicking headband keeping sweat and hair out of eyes during running, "
        "cycling, and gym workouts."
    ),
    ("fitness", "reflective_vest"): _desc(
        "Lightweight high-visibility running vest with 360-degree reflective strips "
        "for safe road running in low-light conditions."
    ),
    ("fitness", "sunscreen"): _desc(
        "Sports-grade broad-spectrum sunscreen SPF 50 that stays on during sweating and swimming, "
        "protecting skin on outdoor runs, hikes, and cycle rides."
    ),
    ("fitness", "training_guide"): _desc(
        "Beginner running training log or guide to help structure workouts, track progress, "
        "and build towards a 5K or first race."
    ),
    # ------------------------------------------------------------------
    # TRAVEL
    # ------------------------------------------------------------------
    ("travel", "travel_pillow"): _desc(
        "Ergonomic neck or inflatable travel pillow providing head and neck support "
        "on long-haul flights, trains, and road trips."
    ),
    ("travel", "eye_mask"): _desc(
        "Soft, contoured sleep mask blocking light for restful sleep on flights, "
        "in hotels, and during daytime napping."
    ),
    ("travel", "ear_plugs"): _desc(
        "High-fidelity foam or silicone ear plugs reducing noise on flights and in hotels "
        "for better sleep and concentration."
    ),
    ("travel", "socks"): _desc(
        "Graduated compression travel socks improving circulation and reducing swelling "
        "during long-haul flights and extended periods of sitting."
    ),
    ("travel", "toiletry_bag"): _desc(
        "Hanging toiletry bag with multiple compartments for organising skincare, grooming, "
        "and personal care items while travelling."
    ),
    ("travel", "luggage_lock"): _desc(
        "TSA-approved combination or padlock for securing luggage zips and deterring theft "
        "during flights and hotel stays."
    ),
    ("travel", "packing_cubes"): _desc(
        "Lightweight fabric packing cubes for compressing and organising clothes in a suitcase "
        "or backpack, making packing and unpacking faster."
    ),
    ("travel", "travel_adapter"): _desc(
        "Universal travel power adapter for using electronic devices in over 150 countries, "
        "with multiple USB and USB-C charging ports."
    ),
    ("travel", "travel_bottles"): _desc(
        "Leak-proof refillable travel-size bottles (≤100ml) for carrying shampoo, conditioner, "
        "and toiletries in carry-on luggage through airport security."
    ),
    ("travel", "passport_holder"): _desc(
        "RFID-blocking leather or fabric passport holder with slots for cards, boarding passes, "
        "and currency, keeping travel documents organised and secure."
    ),
    ("travel", "umbrella"): _desc(
        "Compact windproof travel umbrella with auto open/close mechanism, "
        "fitting in a handbag or backpack pocket."
    ),
    ("travel", "hand_sanitiser"): _desc(
        "Pocket-size hand sanitiser gel killing 99.9% of bacteria and viruses, "
        "ideal for travel, commuting, and on-the-go hygiene."
    ),
    ("travel", "shampoo"): _desc(
        "Travel-size shampoo (≤100ml) for maintaining hair care routine while travelling, "
        "TSA-compliant for carry-on bags."
    ),
    ("travel", "conditioner"): _desc(
        "Travel-size hair conditioner (≤100ml) for smooth, nourished hair on the go, "
        "TSA-compliant for carry-on luggage."
    ),
    ("travel", "wipes"): _desc(
        "Flushable or antibacterial wet wipes for freshening up during travel, "
        "long journeys, and outdoor activities."
    ),
    ("travel", "lip_balm"): _desc(
        "Moisturising lip balm with SPF protection for dry lips caused by air conditioning, "
        "sun exposure, and cold weather during travel."
    ),
    ("travel", "snack_bar"): _desc(
        "Portable protein or energy snack bar for sustained energy during long journeys, "
        "hiking, and between-meal hunger on the road."
    ),
    ("travel", "neck_gaiter"): _desc(
        "Versatile neck gaiter or buff worn as a scarf, face cover, headband, or sun protection "
        "during outdoor travel and adventure activities."
    ),
    ("travel", "notebook"): _desc(
        "Pocket-sized hardcover notebook for travel journaling, itineraries, sketching, "
        "and capturing memories on the go."
    ),
    ("travel", "travel_pillow_inflatable"): _desc(
        "Lightweight inflatable neck pillow that packs flat in a carry-on bag, "
        "providing comfortable head support on planes, buses, and trains."
    ),
    ("travel", "luggage_tag"): _desc(
        "Durable PU leather or hard-shell luggage tag with RFID protection and privacy flap, "
        "helping identify bags quickly at baggage claim."
    ),
    ("travel", "money_belt"): _desc(
        "Slim RFID-blocking hidden money belt worn under clothing to keep passport, "
        "cards, and cash secure while travelling in crowded areas."
    ),
}


# ---------------------------------------------------------------------------
# Fallback generator for subcategories not in the template table
# ---------------------------------------------------------------------------

def _default_description(product: dict) -> str:
    category = product.get("category", "product")
    subcategory = product.get("subcategory", "item").replace("_", " ")
    title = product.get("title", "")
    tags = product.get("tags", [])
    tag_str = ", ".join(tags[:4]) if tags else ""
    dietary = product.get("dietary_flags", [])
    diet_str = f" Suitable for {', '.join(dietary)} diets." if dietary else ""
    tag_clause = f" Often associated with: {tag_str}." if tag_str else ""
    return (
        f"{title}. A {subcategory} in the {category} category.{tag_clause}{diet_str}"
    )


def _generate_description(product: dict) -> str:
    key = (product.get("category", ""), product.get("subcategory", ""))
    template_fn = _TEMPLATES.get(key)
    if template_fn is not None:
        try:
            return template_fn(product)
        except Exception:
            pass
    return _default_description(product)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def enrich_catalog(
    catalog_path: Path = _CATALOG_PATH,
    dry_run: bool = False,
) -> int:
    """Back-fill descriptions for products with empty description fields.

    Returns the number of products enriched.
    """
    rows: list[dict] = json.loads(catalog_path.read_text(encoding="utf-8"))
    enriched = 0

    for row in rows:
        if not row.get("description", "").strip():
            row["description"] = _generate_description(row)
            enriched += 1

    if not dry_run:
        catalog_path.write_text(
            json.dumps(rows, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"  Enriched {enriched} products in {catalog_path}")
    else:
        print(f"  [DRY RUN] Would enrich {enriched} products")
        # Show a sample
        for row in rows[:3]:
            print(f"  {row['id']}: {row['description'][:100]}")

    return enriched


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Back-fill semantic descriptions for seed catalog products"
    )
    parser.add_argument("--dry-run", action="store_true",
                        help="Print sample output without writing")
    args = parser.parse_args()
    enrich_catalog(dry_run=args.dry_run)
