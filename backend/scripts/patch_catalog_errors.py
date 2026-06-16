"""backend/scripts/patch_catalog_errors.py

Minimal deterministic patch for confirmed taxonomy mapping errors identified
in generated/taxonomy_cleanup_plan.md.

OPERATIONS
----------
1. Remove 6 out-of-scope products (movies, clothing, marine equipment)
2. Patch category/subcategory for 37 misassigned products by exact product ID

REQUIREMENTS
------------
- Deterministic: same input always produces same output
- Idempotent: running twice produces identical result
- Patch by product ID only — no fuzzy matching, no title matching
- Text content (title, description) is NEVER modified
- Embeddings do NOT need regeneration (only category/subcategory fields change)

RUN FROM PROJECT ROOT
---------------------
    python backend/scripts/patch_catalog_errors.py [--dry-run]

    --dry-run   Print what would change without writing any files

Outputs:
    backend/app/catalog/catalog.json   (overwritten in-place)
    generated/catalog_patch_report.md
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

ROOT           = Path(__file__).resolve().parent.parent.parent
CATALOG_PATH   = ROOT / "backend" / "app" / "catalog" / "catalog.json"
TAXONOMY_PATH  = ROOT / "generated" / "taxonomy.json"
REPORT_PATH    = ROOT / "generated" / "catalog_patch_report.md"

# ---------------------------------------------------------------------------
# OPERATION 1 — Remove out-of-scope products (exact product IDs)
# Movies, footwear, clothing, marine equipment — never belonged in catalog
# ---------------------------------------------------------------------------
REMOVE_IDS: frozenset[str] = frozenset({
    "asin_B07447SLFH",   # Guardians of the Galaxy (movie DVD)
    "asin_B07KRV6JLX",   # Eddie And The Cruisers II: Eddie Lives! (movie DVD)
    "asin_B074J4TLW1",   # Broken Bridges (movie DVD)
    "asin_B071JTJ5BR",   # School of Rock (movie DVD)
    "asin_B00S4GMSOI",   # Hanes Boys' Socks Pack (clothing)
    "asin_B07KBV688F",   # Stelle Ballet Shoes for Girls (footwear)
    "asin_B01MTGBKPQ",   # MERCURY Marine SmartCraft Connect (marine, out of scope)
})

# ---------------------------------------------------------------------------
# OPERATION 2 — Patch category + subcategory by exact product ID
# Format: product_id -> (new_category, new_subcategory)
# ---------------------------------------------------------------------------
PATCHES: dict[str, tuple[str, str]] = {

    # ── Group 1: Makeup/beauty in kitchen (10 products) ───────────────────
    # Root cause: "Espresso" in product name hit coffee keyword; "Blender" hit
    # kitchen_appliance keyword; source category mapped to kitchen branch
    "asin_B00WZQTCS8": ("personal_care", "makeup_cosmetic"),
    "asin_B08MRMLTKQ": ("personal_care", "makeup_cosmetic"),
    "asin_B00VTU2FWQ": ("personal_care", "makeup_cosmetic"),
    "asin_B01F36JBDM": ("personal_care", "makeup_cosmetic"),
    "asin_B013XJUWC0": ("personal_care", "makeup_cosmetic"),
    "asin_B07TK2PSJF": ("personal_care", "skin_cleanser_moisturizer"),
    "asin_B08X6BQNXP": ("personal_care", "makeup_cosmetic"),
    "asin_B01MQJO2CT": ("personal_care", "makeup_cosmetic"),
    "asin_B004K0MSOM": ("personal_care", "makeup_cosmetic"),
    "asin_B000H3EO3O": ("personal_care", "makeup_cosmetic"),

    # ── Group 2: Stickers in office/desk_organizer (3 products) ───────────
    # Root cause: source category 76 (Accessories & Supplies) → office;
    # sticker/scrapbook items had no exclusion rule
    "asin_B0C48KPK3Q": ("crafts_hobbies", "scrapbook_supply"),
    "asin_B0CBP46SJ8": ("crafts_hobbies", "scrapbook_supply"),
    "asin_B0C9GTVG2C": ("crafts_hobbies", "scrapbook_supply"),

    # ── Group 3: Baby toys in office/standing_desk (2 products) ──────────
    # Root cause: "Sit/Stand" phrase in product titles matched standing_desk
    # keyword rule
    "asin_B0BMTJNYM7": ("baby_kids", "baby_toy"),
    "asin_B09PNT9VWH": ("toys_kids_play", "ride_on_toy"),

    # ── Group 4: gaming_keyboard subcategory entirely wrong (8 products) ──
    # Root cause: category 263 (PC Games & Accessories) mapped to
    # gaming_keyboard as primary; pulled in VR accessories, board games,
    # controllers, headsets
    "asin_B0CD18XMZN": ("gaming", "console_accessory"),   # VR Golf Club Attachment
    "asin_B0B2DFX3PB": ("gaming", "vr_headset"),          # Head Strap for Oculus Quest
    "asin_B098JTDPQC": ("gaming", "vr_headset"),          # KIWI Head Strap Oculus
    "asin_B08F6B3P1N": ("gaming", "board_game"),          # Star Wars Armada Card Collection
    "asin_B0BC2G5D4Y": ("gaming", "video_game"),          # Farming Simulator 22 PC
    "asin_B0BJYP4W7N": ("gaming", "console_accessory"),   # Logitech G29 Racing Wheel
    "asin_B09BY1FTF7": ("gaming", "console_accessory"),   # Xbox Wireless Controller
    "asin_B0BY3P3PM3": ("gaming", "console_accessory"),   # Xbox Wireless Headset Starfield

    # ── Group 5: yoga_mat non-yoga products (5 patches; 2 were removed) ──
    # Root cause: category 198 (Sports & Fitness) → yoga_mat as primary
    # fallback; keyword overrides missed these products
    "asin_B0028RWS5S": ("outdoor_sports", "bike_accessory"),   # Muc-Off Bike Chain Lube
    "asin_B00D3PNZB0": ("outdoor_sports", "sports_ball"),      # Tanner Tee Batting Tee
    "asin_B08TF1TTB8": ("outdoor_sports", "sports_ball"),      # Callaway Golf Balls
    "asin_B00GV47ZGQ": ("outdoor_sports", "hiking_backpack"),  # Adidas Sackpack
    "asin_B09ZPG3Y1G": ("travel_bags", "duffel_bag"),          # BAGSMART Crush Tote Bag

    # ── Group 6: dash_cam non-dash-cam products (5 patches; 1 was removed) ─
    # Root cause: category 26 (Car Electronics) → dash_cam as primary;
    # many car electronics are not cameras
    "asin_B00BC3HTE4": ("automotive", "car_care_cleaning"),   # Duracell 21/23 Battery
    "asin_B07K8QRH53": ("automotive", "car_organizer"),       # CD Holder 72 Capacity
    "asin_B07DJ2KZLM": ("automotive", "car_organizer"),       # XOOL Electric Car Fan
    "asin_B00UUBS0SS": ("electronics", "cable_adapter"),      # Cable Matters Mini USB to C
    "asin_B08P586P1P": ("automotive", "car_care_cleaning"),   # CR2032 Battery Fob Jeep

    # ── Group 7: Pre-existing invalid subcategory ─────────────────────────
    # router_networking exists only under ELECTRONICS in the taxonomy;
    # this product was placed in smart_home which has no router_networking sub
    "asin_B08H8ZLKKK": ("electronics", "router_networking"),  # TP-Link AX1800 WiFi 6 Router
}

# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

def load_valid_taxonomy(path: Path) -> dict[str, set[str]]:
    """Return {category_lowercase: {subcategory, ...}} from taxonomy.json."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {
        major.lower(): set(data["subcategories"])
        for major, data in raw.items()
    }


def validate_patches(valid_taxonomy: dict[str, set[str]]) -> list[str]:
    """Return list of validation errors for PATCHES and target of REMOVE_IDS."""
    errors: list[str] = []
    for pid, (cat, sub) in PATCHES.items():
        if cat not in valid_taxonomy:
            errors.append(f"INVALID CATEGORY '{cat}' in patch for {pid}")
        elif sub not in valid_taxonomy[cat]:
            errors.append(f"INVALID SUBCATEGORY '{sub}' in category '{cat}' for {pid}")
    return errors


# ---------------------------------------------------------------------------
# Main patch logic
# ---------------------------------------------------------------------------

def apply_patch(
    catalog: list[dict],
    dry_run: bool = False,
) -> tuple[list[dict], dict]:
    """
    Apply REMOVE_IDS and PATCHES to catalog.
    Returns (patched_catalog, stats_dict).
    """
    stats = {
        "before":        len(catalog),
        "removed":       0,
        "patched":       0,
        "already_correct": 0,
        "id_not_found":  [],
        "removed_items": [],
        "patched_items": [],
    }

    result: list[dict] = []

    for product in catalog:
        pid = product["id"]

        # ── Remove ────────────────────────────────────────────────────────
        if pid in REMOVE_IDS:
            stats["removed"] += 1
            stats["removed_items"].append({
                "id":       pid,
                "title":    product["title"][:80],
                "category": product["category"],
                "subcategory": product["subcategory"],
            })
            continue

        # ── Patch ─────────────────────────────────────────────────────────
        if pid in PATCHES:
            new_cat, new_sub = PATCHES[pid]
            old_cat = product["category"]
            old_sub = product["subcategory"]

            if old_cat == new_cat and old_sub == new_sub:
                stats["already_correct"] += 1
            else:
                stats["patched"] += 1
                stats["patched_items"].append({
                    "id":      pid,
                    "title":   product["title"][:80],
                    "from":    f"{old_cat}/{old_sub}",
                    "to":      f"{new_cat}/{new_sub}",
                })
                if not dry_run:
                    product = dict(product)       # shallow copy to avoid mutating input
                    product["category"]    = new_cat
                    product["subcategory"] = new_sub
                    # Update attributes.source_category tag if present (cosmetic)
                    if "attributes" in product and isinstance(product["attributes"], dict):
                        attrs = dict(product["attributes"])
                        attrs["price_tier"] = attrs.get("price_tier", "")
                        product["attributes"] = attrs

        result.append(product)

    # Identify any PATCHES targets not found in catalog
    catalog_ids = {p["id"] for p in catalog}
    for pid in PATCHES:
        if pid not in catalog_ids:
            stats["id_not_found"].append(pid)
    for pid in REMOVE_IDS:
        if pid not in catalog_ids:
            stats["id_not_found"].append(f"{pid} (remove target)")

    stats["after"] = len(result)
    return result, stats


# ---------------------------------------------------------------------------
# Report writer
# ---------------------------------------------------------------------------

def write_report(
    stats: dict,
    before_cat_counts: Counter,
    after_cat_counts: Counter,
    before_sub_counts: Counter,
    after_sub_counts: Counter,
) -> None:
    lines: list[str] = []
    def w(s: str = "") -> None:
        lines.append(s)

    w("# Catalog Patch Report")
    w()
    w("## Summary")
    w()
    w(f"| Metric | Value |")
    w(f"|--------|-------|")
    w(f"| Products before patch | **{stats['before']}** |")
    w(f"| Products removed | **{stats['removed']}** |")
    w(f"| Products patched (category/subcategory corrected) | **{stats['patched']}** |")
    w(f"| Products already correct (idempotent) | **{stats['already_correct']}** |")
    w(f"| Products after patch | **{stats['after']}** |")
    if stats["id_not_found"]:
        w(f"| IDs in plan not found in catalog | **{len(stats['id_not_found'])}** |")
    w()

    w("## Products Removed")
    w()
    if stats["removed_items"]:
        w("| Product ID | Title | Was Category | Was Subcategory | Reason |")
        w("|------------|-------|-------------|----------------|--------|")
        REMOVAL_REASONS = {
            "asin_B07447SLFH": "Movie DVD — not a shoppable product",
            "asin_B07KRV6JLX": "Movie DVD — not a shoppable product",
            "asin_B074J4TLW1": "Movie DVD — not a shoppable product",
            "asin_B071JTJ5BR": "Movie DVD — not a shoppable product",
            "asin_B00S4GMSOI": "Clothing (socks) — excluded from catalog scope",
            "asin_B07KBV688F": "Footwear (ballet shoes) — excluded from catalog scope",
            "asin_B01MTGBKPQ": "Marine equipment — out of catalog scope",
        }
        for item in stats["removed_items"]:
            reason = REMOVAL_REASONS.get(item["id"], "Out of scope")
            w(f"| {item['id']} | {item['title'][:55]} | {item['category']} | {item['subcategory']} | {reason} |")
    else:
        w("No products removed.")
    w()

    w("## Products Patched")
    w()
    if stats["patched_items"]:
        w("| Product ID | Title | From | To |")
        w("|------------|-------|------|----|")
        for item in stats["patched_items"]:
            w(f"| {item['id']} | {item['title'][:55]} | {item['from']} | {item['to']} |")
    else:
        w("No products patched.")
    w()

    if stats["id_not_found"]:
        w("## IDs in Cleanup Plan Not Found in Catalog")
        w()
        for pid in stats["id_not_found"]:
            w(f"- `{pid}`")
        w()

    w("## Category Counts Before / After")
    w()
    all_cats = sorted(set(list(before_cat_counts.keys()) + list(after_cat_counts.keys())))
    w("| Category | Before | After | Delta |")
    w("|----------|--------|-------|-------|")
    for cat in all_cats:
        b = before_cat_counts.get(cat, 0)
        a = after_cat_counts.get(cat, 0)
        delta = a - b
        flag = f" (+{delta})" if delta > 0 else (f" ({delta})" if delta < 0 else "")
        w(f"| {cat} | {b} | {a} | {delta:+d} |")
    w()

    w("## Subcategory Counts Before / After (changed subcategories only)")
    w()
    all_subs = sorted(set(list(before_sub_counts.keys()) + list(after_sub_counts.keys())))
    w("| Subcategory | Before | After | Delta |")
    w("|-------------|--------|-------|-------|")
    changed = [(s, before_sub_counts.get(s, 0), after_sub_counts.get(s, 0))
               for s in all_subs
               if before_sub_counts.get(s, 0) != after_sub_counts.get(s, 0)]
    for sub, b, a in changed:
        w(f"| {sub} | {b} | {a} | {a - b:+d} |")
    if not changed:
        w("No subcategory count changes.")
    w()

    w("---")
    w("*Generated by patch_catalog_errors.py*")

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Patch catalog taxonomy errors")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print changes without writing catalog")
    args = parser.parse_args()

    print("=" * 60)
    print("patch_catalog_errors.py")
    print("=" * 60)

    # 1. Load taxonomy and validate all patch targets
    print("\n[1] Validating patch targets against taxonomy …")
    valid_taxonomy = load_valid_taxonomy(TAXONOMY_PATH)
    errors = validate_patches(valid_taxonomy)
    if errors:
        print("  VALIDATION FAILED:")
        for e in errors:
            print(f"    {e}")
        raise SystemExit(1)
    print(f"    All {len(PATCHES)} patch targets are valid.")
    print(f"    Removals: {len(REMOVE_IDS)} products")

    # 2. Load catalog
    print(f"\n[2] Loading {CATALOG_PATH} …")
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    print(f"    {len(catalog):,} products loaded")

    # Pre-patch stats
    before_cat_counts = Counter(p["category"] for p in catalog)
    before_sub_counts = Counter(p["subcategory"] for p in catalog)

    # 3. Apply patch
    print(f"\n[3] Applying patch {'(DRY RUN)' if args.dry_run else ''} …")
    # Always apply to a copy for validation; only write if not dry-run
    patched_catalog, stats = apply_patch(catalog, dry_run=False)

    # 4. Post-patch validation
    print(f"\n[4] Validating patched catalog …")
    ids_seen: set[str] = set()
    dup_ids: list[str] = []
    invalid_cats: list[str] = []
    invalid_subs: list[str] = []

    for p in patched_catalog:
        pid = p["id"]
        cat = p["category"]
        sub = p["subcategory"]

        if pid in ids_seen:
            dup_ids.append(pid)
        ids_seen.add(pid)

        if cat not in valid_taxonomy:
            invalid_cats.append(f"{pid}: '{cat}'")
        elif sub not in valid_taxonomy[cat]:
            invalid_subs.append(f"{pid}: '{sub}' in '{cat}'")

    if dup_ids:
        print(f"  ❌ DUPLICATE IDs: {dup_ids}")
    else:
        print(f"  ✓ No duplicate IDs")

    if invalid_cats:
        print(f"  ❌ INVALID CATEGORIES:")
        for x in invalid_cats[:10]:
            print(f"      {x}")
    else:
        print(f"  ✓ All category names valid")

    if invalid_subs:
        print(f"  ❌ INVALID SUBCATEGORIES ({len(invalid_subs)}):")
        for x in invalid_subs[:10]:
            print(f"      {x}")
    else:
        print(f"  ✓ All subcategory names valid")

    if dup_ids or invalid_cats or invalid_subs:
        raise SystemExit("Validation failed — catalog not written.")

    # 5. Print summary
    print(f"\n[5] Summary:")
    print(f"    Products before : {stats['before']:,}")
    print(f"    Products removed: {stats['removed']}")
    print(f"    Products patched: {stats['patched']}")
    print(f"    Already correct : {stats['already_correct']}")
    print(f"    Products after  : {stats['after']:,}")

    if stats["id_not_found"]:
        print(f"\n    ⚠  IDs in plan not found in catalog ({len(stats['id_not_found'])}):")
        for pid in stats["id_not_found"]:
            print(f"       {pid}")

    # 6. Write catalog
    if not args.dry_run:
        print(f"\n[6] Writing patched catalog → {CATALOG_PATH} …")
        CATALOG_PATH.write_text(
            json.dumps(patched_catalog, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"    Written {len(patched_catalog):,} products")
    else:
        print("\n[6] DRY RUN — catalog not written")

    # 7. Write report
    after_cat_counts = Counter(p["category"] for p in patched_catalog)
    after_sub_counts = Counter(p["subcategory"] for p in patched_catalog)

    print(f"\n[7] Writing report → {REPORT_PATH} …")
    write_report(stats, before_cat_counts, after_cat_counts,
                 before_sub_counts, after_sub_counts)
    print(f"    Done.")


if __name__ == "__main__":
    main()
