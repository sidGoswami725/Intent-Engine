"""scripts/add_targeted_products.py — add targeted products for decomposition gap validation.

Adds ~40 new SKUs covering the subcategories that Nova requests for the four
validation scenarios but which are missing from the catalog:

  Movie night  : projector, popcorn_maker, sound_system, projector_screen,
                 snack_bowl, throw_blanket, sofa (mapped to storage_box as closest,
                 but better to add a seating subcategory)
  Camping      : sleeping_bag, camping_stove, tent (outdoor gear missing)
  Home office  : monitor (exists in electronics), laptop (exists) — already works
  Gaming       : gaming_chair, gaming_monitor, gaming_desk (gaming category gaps)
  Moving       : bed_frame, mattress, kitchen_set, rug, microwave (home/kitchen)

Run from project root:
    python scripts/add_targeted_products.py
"""

from __future__ import annotations

import json
from pathlib import Path

_CATALOG_PATH = Path(__file__).parent.parent / "app" / "catalog" / "catalog.json"

NEW_PRODUCTS = [
    # -----------------------------------------------------------------------
    # MOVIE NIGHT — home category, new subcategories
    # -----------------------------------------------------------------------
    {
        "id": "sku_home_projector_01_anker_nebula_capsule",
        "title": "Anker Nebula Capsule Mini Projector",
        "category": "home",
        "subcategory": "projector",
        "price": 299.99, "rating": 4.5, "review_count": 3800,
        "availability": "in_stock", "delivery_eta_min": 1440,
        "attributes": {"resolution": "854x480", "brightness_lumens": 100},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["projector", "portable", "home-cinema", "movie-night"],
        "sponsored": False, "image_url": None,
        "description": "Compact portable projector perfect for movie nights and home cinema, with built-in speaker and Android OS for streaming.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_home_projector_02_viewsonic_m2e",
        "title": "ViewSonic M2e Full HD Portable Projector",
        "category": "home",
        "subcategory": "projector",
        "price": 449.99, "rating": 4.6, "review_count": 1200,
        "availability": "in_stock", "delivery_eta_min": 1440,
        "attributes": {"resolution": "1920x1080", "brightness_lumens": 400},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["projector", "full-hd", "portable", "home-cinema", "movie-night"],
        "sponsored": False, "image_url": None,
        "description": "Full HD portable projector with 400 ANSI lumens, Harman Kardon speaker, and USB-C input for vibrant home movie experiences.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_home_projector_screen_01_100inch",
        "title": "100-inch Portable Projector Screen",
        "category": "home",
        "subcategory": "projector_screen",
        "price": 49.99, "rating": 4.4, "review_count": 2100,
        "availability": "in_stock", "delivery_eta_min": 60,
        "attributes": {"size_inch": 100, "type": "tripod"},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["projector-screen", "portable", "home-cinema", "movie-night"],
        "sponsored": False, "image_url": None,
        "description": "Foldable 100-inch projection screen with tripod stand for movie nights, presentations, and outdoor cinema events.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_home_sound_system_01_sonos_beam",
        "title": "Sonos Beam Compact Soundbar",
        "category": "home",
        "subcategory": "sound_system",
        "price": 449.00, "rating": 4.7, "review_count": 5200,
        "availability": "in_stock", "delivery_eta_min": 1440,
        "attributes": {"connectivity": "HDMI ARC, WiFi", "dolby_atmos": True},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["soundbar", "home-cinema", "movie-night", "audio", "sonos"],
        "sponsored": False, "image_url": None,
        "description": "Compact smart soundbar with Dolby Atmos and built-in voice assistants, delivering rich cinematic audio for movie nights.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_home_sound_system_02_bose_solo",
        "title": "Bose Solo 5 TV Sound System",
        "category": "home",
        "subcategory": "sound_system",
        "price": 199.00, "rating": 4.5, "review_count": 4100,
        "availability": "in_stock", "delivery_eta_min": 60,
        "attributes": {"connectivity": "optical, coaxial, aux"},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["soundbar", "tv-audio", "home-cinema", "movie-night", "bose"],
        "sponsored": False, "image_url": None,
        "description": "Single-piece TV sound system delivering noticeably better audio than TV speakers, with dialogue mode for clearer movie speech.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_home_popcorn_maker_01_andrew_james",
        "title": "Andrew James Hot Air Popcorn Maker",
        "category": "home",
        "subcategory": "popcorn_maker",
        "price": 24.99, "rating": 4.4, "review_count": 3400,
        "availability": "in_stock", "delivery_eta_min": 30,
        "attributes": {"type": "hot_air", "capacity_l": 1.2},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["popcorn-maker", "movie-night", "kitchen", "snack", "appliance"],
        "sponsored": False, "image_url": None,
        "description": "Oil-free hot air popcorn machine for healthy cinema-style popcorn at home, making up to 1.2L in minutes.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_home_popcorn_maker_02_cuisinart_cpm",
        "title": "Cuisinart CPM-100 EasyPop Popcorn Maker",
        "category": "home",
        "subcategory": "popcorn_maker",
        "price": 39.99, "rating": 4.5, "review_count": 1800,
        "availability": "in_stock", "delivery_eta_min": 30,
        "attributes": {"type": "stovetop_style", "lid": "serving_bowl"},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["popcorn-maker", "movie-night", "kitchen", "snack", "cuisinart"],
        "sponsored": False, "image_url": None,
        "description": "Classic popcorn maker with lid that doubles as a serving bowl, ideal for movie nights and entertaining guests.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_home_throw_blanket_01_fleece",
        "title": "Bedsure Sherpa Fleece Throw Blanket",
        "category": "home",
        "subcategory": "throw_blanket",
        "price": 29.99, "rating": 4.7, "review_count": 18000,
        "availability": "in_stock", "delivery_eta_min": 30,
        "attributes": {"material": "sherpa_fleece", "size_cm": "127x152"},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["blanket", "throw", "cosy", "movie-night", "home"],
        "sponsored": False, "image_url": None,
        "description": "Ultra-soft sherpa fleece throw blanket, perfect for cosy movie nights, sofa snuggling, and staying warm indoors.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_home_throw_blanket_02_knit",
        "title": "PAVILIA Chunky Knit Throw Blanket",
        "category": "home",
        "subcategory": "throw_blanket",
        "price": 44.99, "rating": 4.6, "review_count": 7200,
        "availability": "in_stock", "delivery_eta_min": 30,
        "attributes": {"material": "chunky_knit", "size_cm": "127x152"},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["blanket", "throw", "knit", "movie-night", "home", "decor"],
        "sponsored": False, "image_url": None,
        "description": "Stylish chunky hand-knit throw blanket adding warmth and texture to sofas and beds during movie nights.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    # -----------------------------------------------------------------------
    # CAMPING — outdoor category, missing subcategories
    # -----------------------------------------------------------------------
    {
        "id": "sku_outdoor_sleeping_bag_01_snugpak",
        "title": "Snugpak Softie 6 Sleeping Bag",
        "category": "outdoor",
        "subcategory": "sleeping_bag",
        "price": 79.99, "rating": 4.5, "review_count": 2800,
        "availability": "in_stock", "delivery_eta_min": 1440,
        "attributes": {"temp_rating_c": 6, "weight_g": 820},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["sleeping-bag", "camping", "outdoor", "hiking", "3-season"],
        "sponsored": False, "image_url": None,
        "description": "Lightweight 3-season sleeping bag rated to 6°C, packed in a stuff sack for backpacking, camping, and festivals.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_outdoor_sleeping_bag_02_vango",
        "title": "Vango Nitestar Alpha 250 Sleeping Bag",
        "category": "outdoor",
        "subcategory": "sleeping_bag",
        "price": 54.99, "rating": 4.4, "review_count": 1600,
        "availability": "in_stock", "delivery_eta_min": 1440,
        "attributes": {"temp_rating_c": 2, "weight_g": 1100},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["sleeping-bag", "camping", "outdoor", "budget", "family"],
        "sponsored": False, "image_url": None,
        "description": "Affordable sleeping bag suitable for camping in temperatures down to 2°C, with a comfortable mummy shape.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_outdoor_tent_01_vango_storm",
        "title": "Vango Storm 300 3-Person Tent",
        "category": "outdoor",
        "subcategory": "tent",
        "price": 149.99, "rating": 4.5, "review_count": 1400,
        "availability": "in_stock", "delivery_eta_min": 1440,
        "attributes": {"capacity_persons": 3, "seasons": 3, "weight_g": 3200},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["tent", "camping", "outdoor", "3-person", "3-season"],
        "sponsored": False, "image_url": None,
        "description": "Freestanding 3-person 3-season dome tent with full flysheet, sewn-in groundsheet, and large porch for gear storage.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_outdoor_tent_02_quechua_arpenaz",
        "title": "Quechua Arpenaz 2 Person Camping Tent",
        "category": "outdoor",
        "subcategory": "tent",
        "price": 69.99, "rating": 4.4, "review_count": 3200,
        "availability": "in_stock", "delivery_eta_min": 1440,
        "attributes": {"capacity_persons": 2, "seasons": 3, "weight_g": 2100},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["tent", "camping", "outdoor", "2-person", "lightweight"],
        "sponsored": False, "image_url": None,
        "description": "Easy-pitch 2-person camping tent weighing 2.1kg, with a 200cm x 120cm sleeping area and 90cm peak height.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_outdoor_camping_stove_01_jetboil",
        "title": "Jetboil Flash Camping Stove System",
        "category": "outdoor",
        "subcategory": "camping_stove",
        "price": 89.99, "rating": 4.7, "review_count": 4100,
        "availability": "in_stock", "delivery_eta_min": 60,
        "attributes": {"boil_time_s": 100, "fuel_type": "isobutane"},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["camping-stove", "camping", "outdoor", "cooking", "backpacking"],
        "sponsored": False, "image_url": None,
        "description": "Integrated all-in-one camping stove and cup system that boils 500ml of water in 100 seconds, ideal for backpacking and camping trips.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_outdoor_camping_stove_02_msr_pocket",
        "title": "MSR PocketRocket 2 Ultralight Stove",
        "category": "outdoor",
        "subcategory": "camping_stove",
        "price": 44.99, "rating": 4.7, "review_count": 5600,
        "availability": "in_stock", "delivery_eta_min": 60,
        "attributes": {"weight_g": 73, "fuel_type": "isobutane", "boil_time_s": 210},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["camping-stove", "ultralight", "outdoor", "cooking", "backpacking"],
        "sponsored": False, "image_url": None,
        "description": "Award-winning ultralight camping stove weighing only 73g, compatible with all standard threaded isobutane canisters.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_outdoor_camping_mat_01_thermarest",
        "title": "Therm-a-Rest Z Lite Sol Foam Sleeping Mat",
        "category": "outdoor",
        "subcategory": "sleeping_mat",
        "price": 44.99, "rating": 4.6, "review_count": 3800,
        "availability": "in_stock", "delivery_eta_min": 60,
        "attributes": {"r_value": 2.0, "weight_g": 410, "type": "foam"},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["sleeping-mat", "foam-mat", "camping", "outdoor", "backpacking"],
        "sponsored": False, "image_url": None,
        "description": "Lightweight foam sleeping mat with silver thermal reflective coating providing R-value 2.0 for 3-season camping.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    # -----------------------------------------------------------------------
    # GAMING — gaming category, missing subcategories
    # -----------------------------------------------------------------------
    {
        "id": "sku_gaming_gaming_chair_01_secretlab",
        "title": "Secretlab TITAN Evo Gaming Chair",
        "category": "gaming",
        "subcategory": "gaming_chair",
        "price": 449.00, "rating": 4.7, "review_count": 12000,
        "availability": "in_stock", "delivery_eta_min": 1440,
        "attributes": {"lumbar_support": "magnetic", "armrests": "4D"},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["gaming-chair", "ergonomic", "gaming", "desk-chair", "secretlab"],
        "sponsored": False, "image_url": None,
        "description": "Premium gaming chair with 4D adjustable armrests, magnetic lumbar support, and full-length recline for long gaming sessions.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_gaming_gaming_chair_02_noblechairs",
        "title": "noblechairs HERO Gaming Chair",
        "category": "gaming",
        "subcategory": "gaming_chair",
        "price": 329.00, "rating": 4.6, "review_count": 4200,
        "availability": "in_stock", "delivery_eta_min": 1440,
        "attributes": {"lumbar_support": "adjustable", "material": "faux_leather"},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["gaming-chair", "ergonomic", "gaming", "faux-leather"],
        "sponsored": False, "image_url": None,
        "description": "Premium faux-leather gaming chair with integrated lumbar support cushion and 135-degree recline for marathon gaming sessions.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_gaming_gaming_monitor_01_benq_mobiuz",
        "title": "BenQ MOBIUZ EX2510S 24.5-inch Gaming Monitor",
        "category": "gaming",
        "subcategory": "gaming_monitor",
        "price": 249.99, "rating": 4.6, "review_count": 3100,
        "availability": "in_stock", "delivery_eta_min": 1440,
        "attributes": {"refresh_hz": 165, "response_ms": 1, "panel": "IPS", "resolution": "1080p"},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["gaming-monitor", "165hz", "ips", "gaming", "1080p"],
        "sponsored": False, "image_url": None,
        "description": "24.5-inch IPS gaming monitor with 165Hz refresh rate and 1ms response time, delivering smooth competitive gameplay.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_gaming_gaming_monitor_02_lg_ultragear",
        "title": "LG UltraGear 27GL83A 27-inch QHD Gaming Monitor",
        "category": "gaming",
        "subcategory": "gaming_monitor",
        "price": 349.99, "rating": 4.7, "review_count": 5800,
        "availability": "in_stock", "delivery_eta_min": 1440,
        "attributes": {"refresh_hz": 144, "response_ms": 1, "panel": "Nano IPS", "resolution": "1440p"},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["gaming-monitor", "144hz", "qhd", "gaming", "lg", "nano-ips"],
        "sponsored": False, "image_url": None,
        "description": "27-inch QHD Nano IPS gaming monitor with 144Hz refresh rate and NVIDIA G-SYNC compatibility for immersive gaming.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_gaming_gaming_desk_01_arozzi",
        "title": "Arozzi Arena Gaming Desk",
        "category": "gaming",
        "subcategory": "gaming_desk",
        "price": 299.99, "rating": 4.5, "review_count": 2800,
        "availability": "in_stock", "delivery_eta_min": 1440,
        "attributes": {"width_cm": 160, "full_surface_mat": True},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["gaming-desk", "desk", "gaming", "wide", "mousepad"],
        "sponsored": False, "image_url": None,
        "description": "Wide gaming desk with full-surface desk mat, cable management holes, and headset hooks for a clean gaming setup.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_gaming_gaming_desk_02_atlantic",
        "title": "Atlantic Gaming Original Gaming Desk",
        "category": "gaming",
        "subcategory": "gaming_desk",
        "price": 159.99, "rating": 4.4, "review_count": 1900,
        "availability": "in_stock", "delivery_eta_min": 1440,
        "attributes": {"width_cm": 140, "cable_management": True},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["gaming-desk", "desk", "gaming", "setup", "accessories"],
        "sponsored": False, "image_url": None,
        "description": "Dedicated gaming desk with built-in controller stand, headset hook, speaker stands, and cable management features.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    # -----------------------------------------------------------------------
    # MOVING INTO NEW APARTMENT — home and kitchen, missing subcategories
    # -----------------------------------------------------------------------
    {
        "id": "sku_home_bed_frame_01_ikea_malm",
        "title": "IKEA MALM Full/Double Bed Frame",
        "category": "home",
        "subcategory": "bed_frame",
        "price": 149.99, "rating": 4.5, "review_count": 8900,
        "availability": "in_stock", "delivery_eta_min": 4320,
        "attributes": {"size": "double", "material": "wood", "headboard": True},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["bed-frame", "bedroom", "furniture", "home", "ikea"],
        "sponsored": False, "image_url": None,
        "description": "Classic low-profile bed frame in white stained oak veneer with two large under-bed storage drawers, suitable for double mattresses.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_home_mattress_01_emma",
        "title": "Emma Original Double Mattress",
        "category": "home",
        "subcategory": "mattress",
        "price": 499.00, "rating": 4.6, "review_count": 12000,
        "availability": "in_stock", "delivery_eta_min": 4320,
        "attributes": {"size": "double", "type": "memory_foam", "firmness": "medium"},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["mattress", "bedroom", "sleep", "home", "foam"],
        "sponsored": False, "image_url": None,
        "description": "Award-winning medium-firm memory foam mattress with climate-regulating cover, delivering pressure relief and spinal support.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_home_rug_01_ikea_adum",
        "title": "IKEA ÅDUM High Pile Rug 200x300cm",
        "category": "home",
        "subcategory": "rug",
        "price": 129.00, "rating": 4.4, "review_count": 5400,
        "availability": "in_stock", "delivery_eta_min": 4320,
        "attributes": {"size_cm": "200x300", "pile": "high", "material": "polyester"},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["rug", "carpet", "living-room", "home", "decor"],
        "sponsored": False, "image_url": None,
        "description": "High-pile soft area rug adding warmth and texture to living rooms and bedrooms, easy to vacuum clean.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_kitchen_microwave_01_panasonic",
        "title": "Panasonic NN-E28JBM 800W Microwave",
        "category": "kitchen",
        "subcategory": "microwave",
        "price": 79.99, "rating": 4.5, "review_count": 4200,
        "availability": "in_stock", "delivery_eta_min": 60,
        "attributes": {"watts": 800, "capacity_l": 23, "type": "solo"},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["microwave", "kitchen", "cooking", "appliance", "compact"],
        "sponsored": False, "image_url": None,
        "description": "800W compact solo microwave with 23L capacity, 5 power levels, and easy-clean interior for everyday reheating and defrosting.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_kitchen_microwave_02_russell_hobbs",
        "title": "Russell Hobbs RHM2363 800W Microwave",
        "category": "kitchen",
        "subcategory": "microwave",
        "price": 64.99, "rating": 4.4, "review_count": 3100,
        "availability": "in_stock", "delivery_eta_min": 60,
        "attributes": {"watts": 800, "capacity_l": 23, "type": "solo"},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["microwave", "kitchen", "cooking", "appliance", "budget"],
        "sponsored": False, "image_url": None,
        "description": "Compact 23L 800W microwave oven with 5 power levels and 35-minute timer, ideal for student flats and first apartments.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_kitchen_toaster_01_dualit",
        "title": "Dualit 2-Slice Toaster",
        "category": "kitchen",
        "subcategory": "toaster",
        "price": 79.99, "rating": 4.6, "review_count": 2900,
        "availability": "in_stock", "delivery_eta_min": 30,
        "attributes": {"slots": 2, "wattage": 900},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["toaster", "kitchen", "breakfast", "appliance"],
        "sponsored": False, "image_url": None,
        "description": "Handmade in the UK, this 2-slice toaster features variable browning control and a removable crumb tray for easy cleaning.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_kitchen_kettle_01_russell_hobbs",
        "title": "Russell Hobbs 21370 Stylist Kettle 1.7L",
        "category": "kitchen",
        "subcategory": "kettle",
        "price": 29.99, "rating": 4.5, "review_count": 7800,
        "availability": "in_stock", "delivery_eta_min": 15,
        "attributes": {"capacity_l": 1.7, "wattage": 2400, "boil_time_s": 65},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["kettle", "kitchen", "appliance", "hot-drinks"],
        "sponsored": False, "image_url": None,
        "description": "1.7L rapid boil kettle with auto shut-off, dry boil protection, and concealed heating element for easy cleaning.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
    {
        "id": "sku_home_curtains_01_ikea_merete",
        "title": "IKEA MERETE Room Darkening Curtains",
        "category": "home",
        "subcategory": "curtains",
        "price": 39.99, "rating": 4.4, "review_count": 4100,
        "availability": "in_stock", "delivery_eta_min": 1440,
        "attributes": {"type": "blackout", "size_cm": "145x250"},
        "dietary_flags": [], "provides": {}, "requires": {},
        "tags": ["curtains", "blackout", "bedroom", "home", "window"],
        "sponsored": False, "image_url": None,
        "description": "Room-darkening curtains blocking out light for better sleep, suitable for bedrooms and home offices.",
        "compatibility_metadata": {}, "image_url_placeholder": ""
    },
]


def add_products() -> None:
    existing = json.loads(_CATALOG_PATH.read_text(encoding="utf-8"))
    existing_ids = {p["id"] for p in existing}

    added = 0
    for p in NEW_PRODUCTS:
        if p["id"] not in existing_ids:
            existing.append(p)
            added += 1

    _CATALOG_PATH.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Added {added} new products. Total: {len(existing)}")

    # Summary by new categories
    from collections import Counter
    new_cats = Counter(p["category"] for p in NEW_PRODUCTS)
    new_subs = Counter(p["subcategory"] for p in NEW_PRODUCTS)
    print("\nNew subcategories added:")
    for sub, n in sorted(new_subs.items()):
        print(f"  {sub}: {n} products")


if __name__ == "__main__":
    add_products()
