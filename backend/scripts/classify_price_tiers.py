"""backend/scripts/classify_price_tiers.py

Price-tier classification layer for the intent-commerce catalog pipeline.

WHAT THIS SCRIPT DOES
---------------------
1. Loads generated/scored_products.csv  (output of score_products.py)
2. Computes per-subcategory price-tier boundaries (p33 / p67 of valid prices)
3. Assigns every product a price_tier: Budget | Mid-range | Premium | Unknown
4. Writes two artifacts:
     generated/price_tier_boundaries.csv  — one row per subcategory with
                                            boundary values and product counts
     generated/price_tiered_products.csv  — full product table with
                                            price_tier column updated/confirmed

WHAT THIS SCRIPT DOES NOT DO
-----------------------------
- No scoring changes
- No product selection
- No catalog output

TIER CLASSIFICATION RULES
--------------------------
Per-subcategory quantile split on price_numeric (products with valid price > 0):

    Budget    : price <= p33
    Mid-range : p33 < price <= p67
    Premium   : price > p67

Edge cases:
  - price is zero, negative, or missing → "Unknown"
  - subcategory has fewer than 6 valid prices → entire subcategory is "Mid-range"
    (not enough data to compute meaningful boundaries)
  - all prices in a subcategory are identical → all "Mid-range"

The p33/p67 split (rather than p25/p75 or min/max thirds) is chosen deliberately:
  - It produces roughly equal-sized tiers, which is important for diversity-aware
    selection (we want to be able to fill each tier slot)
  - It is robust to the long price tails present in Amazon data
  - It is reproducible — same data always produces same boundaries

RUN FROM PROJECT ROOT
---------------------
    python backend/scripts/classify_price_tiers.py

Inputs:  generated/scored_products.csv
Outputs: generated/price_tier_boundaries.csv
         generated/price_tiered_products.csv
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT          = Path(__file__).resolve().parent.parent.parent
INPUT_CSV     = ROOT / "generated" / "scored_products.csv"
BOUNDARIES_CSV = ROOT / "generated" / "price_tier_boundaries.csv"
OUTPUT_CSV    = ROOT / "generated" / "price_tiered_products.csv"

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
TIER_LOW_Q   = 0.33   # Budget / Mid-range split
TIER_HIGH_Q  = 0.67   # Mid-range / Premium split
MIN_PRODUCTS = 6      # minimum valid-price products needed to compute boundaries

TIER_BUDGET   = "Budget"
TIER_MID      = "Mid-range"
TIER_PREMIUM  = "Premium"
TIER_UNKNOWN  = "Unknown"


# ---------------------------------------------------------------------------
# Core classification logic
# ---------------------------------------------------------------------------

def compute_boundaries(df: pd.DataFrame) -> pd.DataFrame:
    """
    For each subcategory compute p33 and p67 of price_numeric
    (among products with price > 0).

    Returns a DataFrame with columns:
        subcategory, major_category,
        n_valid_prices, p33, p67,
        n_budget, n_mid, n_premium, n_unknown
    """
    records = []

    for subcat, group in df.groupby("subcategory"):
        major = group["major_category"].iloc[0]
        valid = group.loc[group["price_numeric"] > 0, "price_numeric"].dropna()
        n_valid = len(valid)

        if n_valid < MIN_PRODUCTS or valid.nunique() == 1:
            p33 = float("nan")
            p67 = float("nan")
        else:
            p33 = float(valid.quantile(TIER_LOW_Q))
            p67 = float(valid.quantile(TIER_HIGH_Q))

        records.append({
            "subcategory":   subcat,
            "major_category": major,
            "n_valid_prices": n_valid,
            "p33":           round(p33, 2) if not pd.isna(p33) else None,
            "p67":           round(p67, 2) if not pd.isna(p67) else None,
        })

    return pd.DataFrame(records).sort_values(
        ["major_category", "subcategory"]
    ).reset_index(drop=True)


def apply_tiers(df: pd.DataFrame, boundaries: pd.DataFrame) -> pd.DataFrame:
    """
    Assign price_tier to every row using per-subcategory boundaries.

    Rules:
      price missing/zero → Unknown
      subcategory has no boundaries (< MIN_PRODUCTS) → Mid-range
      price <= p33 → Budget
      price <= p67 → Mid-range
      price >  p67 → Premium
    """
    # Build fast lookup dict
    bounds_map: dict[str, tuple[float | None, float | None]] = {}
    for _, row in boundaries.iterrows():
        p33 = row["p33"] if pd.notna(row["p33"]) else None
        p67 = row["p67"] if pd.notna(row["p67"]) else None
        bounds_map[row["subcategory"]] = (p33, p67)

    prices  = df["price_numeric"].values
    subcats = df["subcategory"].values
    tiers   = []

    for price, subcat in zip(prices, subcats):
        # Missing or zero price
        if pd.isna(price) or price <= 0:
            tiers.append(TIER_UNKNOWN)
            continue

        p33, p67 = bounds_map.get(subcat, (None, None))

        # Not enough data to split
        if p33 is None or p67 is None:
            tiers.append(TIER_MID)
            continue

        if price <= p33:
            tiers.append(TIER_BUDGET)
        elif price <= p67:
            tiers.append(TIER_MID)
        else:
            tiers.append(TIER_PREMIUM)

    df = df.copy()
    df["price_tier"] = tiers
    return df


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main() -> None:
    print("=" * 60)
    print("classify_price_tiers.py")
    print("=" * 60)

    # 1. Load scored products
    print(f"\n[1] Loading {INPUT_CSV} …")
    df = pd.read_csv(INPUT_CSV, dtype=str, low_memory=False)
    df["price_numeric"] = pd.to_numeric(df.get("price_numeric", df.get("price", "")),
                                         errors="coerce")
    total = len(df)
    print(f"    {total:,} rows")

    # 2. Compute boundaries
    print("\n[2] Computing per-subcategory price boundaries …")
    boundaries = compute_boundaries(df)
    n_subcats   = len(boundaries)
    n_no_bounds = boundaries["p33"].isna().sum()
    print(f"    {n_subcats} subcategories")
    print(f"    {n_no_bounds} subcategories with < {MIN_PRODUCTS} valid prices "
          f"(will be labelled Mid-range)")

    # Save boundaries
    boundaries_with_counts = _add_tier_counts(df, boundaries)
    boundaries_with_counts.to_csv(BOUNDARIES_CSV, index=False)
    print(f"    Boundaries written → {BOUNDARIES_CSV}")

    # 3. Apply tiers
    print("\n[3] Applying price tiers …")
    df = apply_tiers(df, boundaries)

    tier_counts = df["price_tier"].value_counts()
    print(f"    Tier distribution:")
    for tier in [TIER_BUDGET, TIER_MID, TIER_PREMIUM, TIER_UNKNOWN]:
        cnt = tier_counts.get(tier, 0)
        print(f"      {tier:<12}: {cnt:>9,}  ({cnt/total*100:.1f}%)")

    # 4. Per-subcategory summary
    print("\n[4] Per-subcategory tier counts (showing subcats with < 30 products):")
    sub_summary = (
        df.groupby(["major_category", "subcategory", "price_tier"])
        .size()
        .unstack(fill_value=0)
        .reset_index()
    )
    # Ensure all tier columns exist
    for col in [TIER_BUDGET, TIER_MID, TIER_PREMIUM, TIER_UNKNOWN]:
        if col not in sub_summary.columns:
            sub_summary[col] = 0
    sub_summary["total"] = (
        sub_summary[TIER_BUDGET]
      + sub_summary[TIER_MID]
      + sub_summary[TIER_PREMIUM]
      + sub_summary[TIER_UNKNOWN]
    )

    thin = sub_summary[sub_summary["total"] < 30].sort_values("total")
    if len(thin) > 0:
        print(f"    {'Subcategory':<34} {'Major':<22} {'B':>6} {'M':>6} {'P':>6} {'Total':>7}")
        print("    " + "-" * 85)
        for _, row in thin.iterrows():
            print(f"    {row['subcategory']:<34} {row['major_category']:<22} "
                  f"{int(row[TIER_BUDGET]):>6} {int(row[TIER_MID]):>6} "
                  f"{int(row[TIER_PREMIUM]):>6} {int(row['total']):>7}")
    else:
        print("    All subcategories have ≥ 30 products.")

    # Full summary for all subcategories
    print(f"\n    Full subcategory tier summary:")
    print(f"    {'Subcategory':<34} {'Major':<22} {'p33':>8} {'p67':>8} "
          f"{'Budget':>8} {'Mid':>8} {'Prem':>8} {'Unk':>6}")
    print("    " + "-" * 110)
    bmap = boundaries.set_index("subcategory")[["p33", "p67"]].to_dict(orient="index")
    for _, row in sub_summary.sort_values(["major_category", "subcategory"]).iterrows():
        sub = row["subcategory"]
        b = bmap.get(sub, {})
        p33_str = f"{b.get('p33', ''):.2f}" if b.get("p33") is not None else "  —  "
        p67_str = f"{b.get('p67', ''):.2f}" if b.get("p67") is not None else "  —  "
        print(f"    {sub:<34} {row['major_category']:<22} {p33_str:>8} {p67_str:>8} "
              f"{int(row[TIER_BUDGET]):>8,} {int(row[TIER_MID]):>8,} "
              f"{int(row[TIER_PREMIUM]):>8,} {int(row.get(TIER_UNKNOWN, 0)):>6,}")

    # 5. Write output
    print(f"\n[5] Writing {OUTPUT_CSV} …")
    df.to_csv(OUTPUT_CSV, index=False)
    print(f"    Written {len(df):,} rows → {OUTPUT_CSV}")
    print("\nDone.")


def _add_tier_counts(df: pd.DataFrame, boundaries: pd.DataFrame) -> pd.DataFrame:
    """Add n_budget / n_mid / n_premium / n_unknown counts to the boundaries table."""
    tiered = apply_tiers(df, boundaries)
    counts = (
        tiered.groupby(["subcategory", "price_tier"])
        .size()
        .unstack(fill_value=0)
        .reset_index()
    )
    for col in [TIER_BUDGET, TIER_MID, TIER_PREMIUM, TIER_UNKNOWN]:
        if col not in counts.columns:
            counts[col] = 0
    counts = counts.rename(columns={
        TIER_BUDGET:  "n_budget",
        TIER_MID:     "n_mid",
        TIER_PREMIUM: "n_premium",
        TIER_UNKNOWN: "n_unknown",
    })
    return boundaries.merge(counts, on="subcategory", how="left").fillna(0)


if __name__ == "__main__":
    main()
