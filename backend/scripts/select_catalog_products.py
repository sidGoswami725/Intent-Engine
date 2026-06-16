"""backend/scripts/select_catalog_products.py

Product selection layer — the final step of the catalog pipeline.

PIPELINE POSITION
-----------------
Stage B1: build_category_mapping.py   → generated/category_mapping.csv
Stage B2: score_products.py           → generated/scored_products.csv
Stage B3: classify_price_tiers.py     → generated/price_tiered_products.csv
Stage B4: select_catalog_products.py  → generated/selected_products.csv  ← THIS FILE

WHAT THIS SCRIPT DOES
---------------------
1. Loads generated/price_tiered_products.csv
2. For every subcategory, runs a 4-step diversity-aware selection:
     a. Determine target product count from the allocation tier table
     b. Split candidates into price tiers (Budget / Mid-range / Premium)
     c. Within each tier, rank by quality_score and apply brand cap
     d. Fill remaining slots round-robin across tiers if any tier runs short
3. Writes generated/selected_products.csv  (the final curated catalog)
4. Prints a catalog selection report and writes reports/catalog_selection_report.md

WHAT THIS SCRIPT DOES NOT DO
-----------------------------
- No scoring or price-tier computation (done upstream)
- No embedding generation
- No scraping

ALLOCATION TIERS (from taxonomy_report.md)
------------------------------------------
Tier 1 — 15–20 products  (high-intent, rich personalization surface)
Tier 2 — 10–14 products  (moderate personalization value)
Tier 3 —  6–9  products  (niche / accessory)
Tier 4 —  4–5  products  (commodity / minimal differentiation)

Target counts used by this script:
  Tier 1 → TARGET_T1 = 18  (midpoint of 15–20)
  Tier 2 → TARGET_T2 = 12  (midpoint of 10–14)
  Tier 3 → TARGET_T3 =  8  (midpoint of  6–9 )
  Tier 4 → TARGET_T4 =  5  (midpoint of  4–5 )

SELECTION ALGORITHM (per subcategory)
--------------------------------------
Given N = target count for this subcategory:

1. Discard products with price_tier = "Unknown" (zero/missing price).
   They cannot support budget/premium personalization signals.

2. Split into tiers: Budget (B), Mid-range (M), Premium (P).

3. Per-tier slots: floor(N / 3) each, then distribute remainder to M, B, P
   in that priority order so mid-range always has at least as many as others.

4. Within each tier, rank by quality_score descending.
   Apply brand cap: max 2 products per brand per tier.
   Brand is matched case-insensitively on the first word of the brand field;
   this handles minor brand-name normalisation issues.

5. If a tier is exhausted before its slot is filled, overflow slots are
   redistributed to other tiers (round-robin: M → B → P → M → …).

6. If a subcategory has < 6 total valid products, take all of them (no cap).

BRAND CAP
---------
BRAND_CAP_PER_TIER = 2

A subcategory with only 1 distinct brand (e.g. Elgato for stream_deck) is
allowed to exceed the cap — we still select up to TARGET products from that
single brand rather than leaving slots empty.

DIVERSITY GUARANTEE
--------------------
After selection, the script verifies and reports:
  - price tier coverage (≥1 product in each tier where possible)
  - brand diversity (flag subcategories with ≤1 distinct brand)
  - minimum product count (flag subcategories with < 4 products)

OUTPUT COLUMNS
--------------
asin, title, major_category, subcategory, brand, price_numeric, price_tier,
stars, reviews, isBestSeller, boughtInLastMonth,
stars_score, review_score, popularity_score, bestseller_bonus, quality_score,
productURL

RUN FROM PROJECT ROOT
---------------------
    python backend/scripts/select_catalog_products.py
"""

from __future__ import annotations

import textwrap
from collections import defaultdict
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT         = Path(__file__).resolve().parent.parent.parent
INPUT_CSV    = ROOT / "generated" / "price_tiered_products.csv"
OUTPUT_CSV   = ROOT / "generated" / "selected_products.csv"
REPORT_MD    = ROOT / "reports"   / "catalog_selection_report.md"

# ---------------------------------------------------------------------------
# Allocation tier targets (midpoints from taxonomy_report.md)
# ---------------------------------------------------------------------------
TARGET_T1 = 18   # Tier 1 high-intent subcategories
TARGET_T2 = 12   # Tier 2 medium
TARGET_T3 =  8   # Tier 3 standard
TARGET_T4 =  5   # Tier 4 minimal

# Subcategory → allocation tier  (from taxonomy_report.md Product Allocation Guidance)
ALLOCATION_TIER: dict[str, int] = {
    # ── Tier 1 ───────────────────────────────────────────────────────────────
    "monitor":          1,
    "keyboard":         1,
    "mouse":            1,
    "laptop":           1,
    "standing_desk":    1,
    "office_chair":     1,
    "headphones":       1,
    "earbuds":          1,
    # ── Tier 2 ───────────────────────────────────────────────────────────────
    "webcam":              2,
    "sitting_desk":        2,
    "office_storage":      2,
    "monitor_arm_stand":   2,
    "printer_scanner":     2,
    "ring_light":          2,
    "creator_lighting":    2,
    "audio_interface":     2,
    "camera":              2,
    "tripod":              2,
    "bluetooth_speaker":   2,
    "gaming_controller":   2,
    "gaming_keyboard":     2,
    "gaming_mouse":        2,
    "kitchen_appliance":   2,
    "cookware":            2,
    # ── Tier 4 (explicit minimal) ─────────────────────────────────────────────
    "mic_accessory":       4,
    "stream_deck":         4,
    "ink_toner":           4,
    "luggage_tag_lock":    4,
    "car_freshener":       4,
    "wiper_blade":         4,
    "projection_screen":   4,
    # everything else → Tier 3 (default)
}

TIER_TARGET = {1: TARGET_T1, 2: TARGET_T2, 3: TARGET_T3, 4: TARGET_T4}

PRICE_TIERS = ["Budget", "Mid-range", "Premium"]
BRAND_CAP_PER_TIER = 2   # max products from one brand per price tier
MIN_PRODUCTS_FLAG  = 4   # flag subcategories with fewer selected products

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def target_for(subcat: str) -> int:
    tier = ALLOCATION_TIER.get(subcat, 3)
    return TIER_TARGET[tier]


def normalise_brand(brand: str) -> str:
    """Case-insensitive first-token normalisation for brand matching."""
    if not brand:
        return "unknown"
    return brand.strip().split()[0].lower()


def tier_slots(n_total: int) -> dict[str, int]:
    """
    Divide n_total slots across Budget / Mid-range / Premium.
    Mid-range gets the remainder if n_total is not divisible by 3.
    """
    base = n_total // 3
    rem  = n_total % 3
    slots = {"Budget": base, "Mid-range": base, "Premium": base}
    # distribute remainder: Mid first, then Budget, then Premium
    extras = ["Mid-range", "Budget", "Premium"]
    for i in range(rem):
        slots[extras[i]] += 1
    return slots


def select_from_tier(
    candidates: pd.DataFrame,
    n_slots: int,
    brand_cap: int,
) -> pd.DataFrame:
    """
    Select up to n_slots products from candidates, respecting brand_cap.
    Candidates must already be sorted by quality_score descending.
    Returns the selected subset (may be < n_slots if not enough candidates).
    """
    if len(candidates) == 0 or n_slots == 0:
        return candidates.iloc[0:0]

    selected_indices = []
    brand_counts: dict[str, int] = defaultdict(int)

    for idx, row in candidates.iterrows():
        if len(selected_indices) >= n_slots:
            break
        nb = normalise_brand(str(row.get("brand", "")))
        # Allow exceeding cap if we'd otherwise get 0 from this tier
        effective_cap = max(brand_cap, n_slots) if candidates["brand"].apply(
            normalise_brand).nunique() <= 1 else brand_cap
        if brand_counts[nb] < effective_cap:
            selected_indices.append(idx)
            brand_counts[nb] += 1

    return candidates.loc[selected_indices]


def select_subcategory(subcat_df: pd.DataFrame, subcat: str) -> pd.DataFrame:
    """
    Full selection pipeline for one subcategory.
    Returns a DataFrame of selected products.
    """
    # 1. Discard Unknown price
    valid = subcat_df[subcat_df["price_tier"] != "Unknown"].copy()
    valid = valid.sort_values("quality_score", ascending=False)

    n_total = target_for(subcat)

    # Edge case: very thin subcategory
    if len(valid) < 6:
        return valid  # take all

    # 2. Split by tier
    by_tier: dict[str, pd.DataFrame] = {
        t: valid[valid["price_tier"] == t] for t in PRICE_TIERS
    }

    # 3. Compute per-tier slot allocation
    slots = tier_slots(n_total)

    # 4. Select from each tier
    selected_parts: list[pd.DataFrame] = []
    overflow = 0  # slots not filled by their intended tier

    # First pass: try to fill each tier
    tier_selected: dict[str, pd.DataFrame] = {}
    for t in PRICE_TIERS:
        sel = select_from_tier(by_tier[t], slots[t], BRAND_CAP_PER_TIER)
        tier_selected[t] = sel
        overflow += slots[t] - len(sel)
        selected_parts.append(sel)

    # 5. Redistribute overflow: give extra slots to other tiers (M → B → P cycle)
    if overflow > 0:
        overflow_order = ["Mid-range", "Budget", "Premium"]
        already_selected_ids = set()
        for part in selected_parts:
            already_selected_ids.update(part.index.tolist())

        for t in overflow_order * 3:  # cycle up to 3 times
            if overflow <= 0:
                break
            remaining = by_tier[t].loc[
                ~by_tier[t].index.isin(already_selected_ids)
            ]
            extra = select_from_tier(remaining, overflow, BRAND_CAP_PER_TIER)
            if len(extra) > 0:
                selected_parts.append(extra)
                already_selected_ids.update(extra.index.tolist())
                overflow -= len(extra)

    result = pd.concat(selected_parts, ignore_index=True)
    # Remove any accidental duplicates (shouldn't happen, but guard)
    result = result.drop_duplicates(subset=["asin"])
    return result


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main() -> None:
    print("=" * 60)
    print("select_catalog_products.py")
    print("=" * 60)

    # 1. Load
    print(f"\n[1] Loading {INPUT_CSV} …")
    df = pd.read_csv(INPUT_CSV, dtype=str, low_memory=False)
    df["quality_score"] = pd.to_numeric(df["quality_score"], errors="coerce").fillna(0)
    df["price_numeric"] = pd.to_numeric(df["price_numeric"], errors="coerce").fillna(0)
    df["stars"]         = pd.to_numeric(df["stars"],         errors="coerce").fillna(0)
    df["price_tier"]    = df["price_tier"].fillna("Unknown")
    df["brand"]         = df["brand"].fillna("Unknown")
    total_input = len(df)
    print(f"    {total_input:,} products | {df['subcategory'].nunique()} subcategories")

    # 2. Select per subcategory
    print("\n[2] Selecting products per subcategory …")
    selected_parts: list[pd.DataFrame] = []
    subcategory_stats: list[dict] = []

    for subcat, group in df.groupby("subcategory"):
        selected = select_subcategory(group, str(subcat))
        selected_parts.append(selected)

        tier_dist = selected["price_tier"].value_counts().to_dict()
        brand_div = selected["brand"].apply(normalise_brand).nunique()
        subcategory_stats.append({
            "subcategory":    subcat,
            "major_category": group["major_category"].iloc[0],
            "target":         target_for(str(subcat)),
            "selected":       len(selected),
            "budget":         tier_dist.get("Budget",    0),
            "mid":            tier_dist.get("Mid-range", 0),
            "premium":        tier_dist.get("Premium",   0),
            "brands":         brand_div,
            "alloc_tier":     ALLOCATION_TIER.get(str(subcat), 3),
        })

    catalog = pd.concat(selected_parts, ignore_index=True)
    print(f"    Selected {len(catalog):,} products from {len(subcategory_stats)} subcategories")

    # 3. Write catalog
    print(f"\n[3] Writing {OUTPUT_CSV} …")
    out_cols = [
        "asin", "title", "major_category", "subcategory",
        "brand", "price_numeric", "price_tier",
        "stars", "reviews", "isBestSeller", "boughtInLastMonth",
        "stars_score", "review_score", "popularity_score",
        "bestseller_bonus", "quality_score",
        "productURL",
    ]
    out_cols = [c for c in out_cols if c in catalog.columns]
    catalog[out_cols].to_csv(OUTPUT_CSV, index=False)
    print(f"    Written → {OUTPUT_CSV}")

    # 4. Generate report
    print("\n[4] Generating report …")
    stats_df = pd.DataFrame(subcategory_stats)
    _print_and_write_report(catalog, stats_df)
    print("\nDone.")


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def _print_and_write_report(catalog: pd.DataFrame, stats: pd.DataFrame) -> None:
    lines: list[str] = []

    def w(s: str = "") -> None:
        print(s)
        lines.append(s)

    w("=" * 70)
    w("CATALOG SELECTION REPORT")
    w("=" * 70)

    # ── Summary ──────────────────────────────────────────────────────────────
    total = len(catalog)
    n_subcats = stats["subcategory"].nunique()
    n_major   = stats["major_category"].nunique()

    w()
    w("## Summary")
    w()
    w(f"| Metric | Value |")
    w(f"|--------|-------|")
    w(f"| Total selected products | **{total:,}** |")
    w(f"| Major categories | **{n_major}** |")
    w(f"| Subcategories covered | **{n_subcats}** |")
    w(f"| Distinct brands (normalised) | "
      f"**{catalog['brand'].apply(normalise_brand).nunique():,}** |")
    w(f"| Avg products per subcategory | "
      f"**{total/n_subcats:.1f}** |")

    # ── Per major category ────────────────────────────────────────────────────
    w()
    w("## Products per Major Category")
    w()
    w(f"| Major Category | Subcats | Products | Avg/Subcat |")
    w(f"|----------------|---------|----------|------------|")
    cat_summary = (
        stats.groupby("major_category")
        .agg(subcats=("subcategory", "count"), products=("selected", "sum"))
        .sort_values("products", ascending=False)
        .reset_index()
    )
    for _, row in cat_summary.iterrows():
        avg = row["products"] / row["subcats"] if row["subcats"] > 0 else 0
        w(f"| {row['major_category']} | {row['subcats']} | "
          f"{int(row['products']):,} | {avg:.1f} |")
    w(f"| **TOTAL** | **{n_subcats}** | **{total:,}** | "
      f"**{total/n_subcats:.1f}** |")

    # ── Per subcategory (full table) ──────────────────────────────────────────
    w()
    w("## Products per Subcategory")
    w()
    w(f"| Subcategory | Major | AllocTier | Target | Selected "
      f"| Budget | Mid | Premium | Brands |")
    w(f"|-------------|-------|-----------|--------|----------|"
      f"--------|-----|---------|--------|")
    for _, row in stats.sort_values(["major_category", "subcategory"]).iterrows():
        flag = " ⚠" if row["selected"] < MIN_PRODUCTS_FLAG else ""
        w(f"| {row['subcategory']} | {row['major_category']} "
          f"| T{int(row['alloc_tier'])} | {int(row['target'])} "
          f"| {int(row['selected'])}{flag} "
          f"| {int(row['budget'])} | {int(row['mid'])} "
          f"| {int(row['premium'])} | {int(row['brands'])} |")

    # ── Price tier distribution ───────────────────────────────────────────────
    w()
    w("## Price Tier Distribution (Catalog-Wide)")
    w()
    tier_counts = catalog["price_tier"].value_counts()
    w(f"| Tier | Count | % |")
    w(f"|------|-------|---|")
    for tier in ["Budget", "Mid-range", "Premium", "Unknown"]:
        cnt = tier_counts.get(tier, 0)
        w(f"| {tier} | {cnt:,} | {cnt/total*100:.1f}% |")

    # ── Brand distribution ────────────────────────────────────────────────────
    w()
    w("## Top 30 Brands by Product Count")
    w()
    brand_counts = (
        catalog["brand"].apply(normalise_brand).value_counts().head(30)
    )
    w(f"| Brand (normalised) | Count |")
    w(f"|--------------------|-------|")
    for brand, cnt in brand_counts.items():
        w(f"| {brand} | {cnt} |")

    # ── Quality score stats ───────────────────────────────────────────────────
    w()
    w("## Quality Score Statistics")
    w()
    q = catalog["quality_score"]
    w(f"| Stat | Value |")
    w(f"|------|-------|")
    for label, val in [
        ("Min",    q.min()),
        ("p10",    q.quantile(0.10)),
        ("p25",    q.quantile(0.25)),
        ("Median", q.median()),
        ("Mean",   q.mean()),
        ("p75",    q.quantile(0.75)),
        ("p90",    q.quantile(0.90)),
        ("Max",    q.max()),
    ]:
        w(f"| {label} | {val:.4f} |")

    # ── Coverage analysis ─────────────────────────────────────────────────────
    w()
    w("## Coverage Analysis")
    w()

    thin = stats[stats["selected"] < MIN_PRODUCTS_FLAG]
    single_brand = stats[stats["brands"] <= 1]
    missing_tier = stats[
        (stats["budget"] == 0) | (stats["mid"] == 0) | (stats["premium"] == 0)
    ]
    below_target = stats[stats["selected"] < stats["target"] * 0.5]

    w(f"| Issue | Count |")
    w(f"|-------|-------|")
    w(f"| Subcategories with < {MIN_PRODUCTS_FLAG} products | {len(thin)} |")
    w(f"| Subcategories with ≤ 1 distinct brand | {len(single_brand)} |")
    w(f"| Subcategories missing a price tier | {len(missing_tier)} |")
    w(f"| Subcategories below 50% of target | {len(below_target)} |")

    if len(thin) > 0:
        w()
        w("### Thin Subcategories (< 4 products)")
        w()
        w("| Subcategory | Major | Selected |")
        w("|-------------|-------|----------|")
        for _, row in thin.iterrows():
            w(f"| {row['subcategory']} | {row['major_category']} | {int(row['selected'])} |")

    if len(single_brand) > 0:
        w()
        w("### Weak Brand Diversity (≤ 1 brand)")
        w()
        w("| Subcategory | Major | Brands | Selected |")
        w("|-------------|-------|--------|----------|")
        for _, row in single_brand.iterrows():
            w(f"| {row['subcategory']} | {row['major_category']} "
              f"| {int(row['brands'])} | {int(row['selected'])} |")

    if len(missing_tier) > 0:
        w()
        w("### Subcategories Missing a Price Tier")
        w()
        w("| Subcategory | Major | B | M | P |")
        w("|-------------|-------|---|---|---|")
        for _, row in missing_tier.iterrows():
            w(f"| {row['subcategory']} | {row['major_category']} "
              f"| {int(row['budget'])} | {int(row['mid'])} | {int(row['premium'])} |")

    # ── Personalization readiness ─────────────────────────────────────────────
    w()
    w("## Personalization-Readiness Analysis")
    w()
    good = stats[(stats["brands"] >= 3) & (stats["budget"] >= 1)
                 & (stats["mid"] >= 1) & (stats["premium"] >= 1)]
    partial = stats[
        ((stats["brands"] >= 2) | (stats["budget"] >= 1)
          | (stats["mid"] >= 1) | (stats["premium"] >= 1))
        & ~stats["subcategory"].isin(good["subcategory"])
    ]
    poor = stats[~stats["subcategory"].isin(good["subcategory"])
                 & ~stats["subcategory"].isin(partial["subcategory"])]

    w(f"Personalization readiness is defined as: ≥3 distinct brands AND "
      f"all three price tiers represented.")
    w()
    w(f"| Status | Subcategories | % of total |")
    w(f"|--------|---------------|------------|")
    w(f"| ✅ Personalization-ready (≥3 brands + all tiers) "
      f"| {len(good)} | {len(good)/n_subcats*100:.0f}% |")
    w(f"| ⚠ Partial (some diversity) "
      f"| {len(partial)} | {len(partial)/n_subcats*100:.0f}% |")
    w(f"| ❌ Poor (single brand or missing tiers) "
      f"| {len(poor)} | {len(poor)/n_subcats*100:.0f}% |")

    # ── Categories requiring special handling ─────────────────────────────────
    w()
    w("## Categories Requiring Special Handling")
    w()
    w("These subcategories need attention before production use:")
    w()

    issues: list[tuple[str, str, str]] = []
    for _, row in stats.iterrows():
        sub = row["subcategory"]
        maj = row["major_category"]
        if row["selected"] < MIN_PRODUCTS_FLAG:
            issues.append((sub, maj, f"Only {int(row['selected'])} products — insufficient for bundle assembly"))
        elif row["brands"] <= 1:
            issues.append((sub, maj, "Single brand — cannot support brand-loyal vs brand-agnostic persona split"))
        elif row["budget"] == 0 or row["premium"] == 0:
            issues.append((sub, maj, "Missing Budget or Premium tier — limits personalization scoring"))

    if issues:
        w(f"| Subcategory | Major | Issue |")
        w(f"|-------------|-------|-------|")
        for sub, maj, issue in sorted(issues):
            w(f"| {sub} | {maj} | {issue} |")
    else:
        w("No critical issues detected.")

    w()
    w("---")
    w("*Report generated by select_catalog_products.py*")

    # Write markdown
    REPORT_MD.parent.mkdir(parents=True, exist_ok=True)
    with open(REPORT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"    Report written → {REPORT_MD}")


if __name__ == "__main__":
    main()
