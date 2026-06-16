"""backend/scripts/score_products.py

Product scoring layer for the intent-commerce catalog pipeline.

WHAT THIS SCRIPT DOES
---------------------
1. Loads generated/category_mapping.csv  (output of build_category_mapping.py)
2. Cleans and normalises numeric fields (stars, reviews, price, boughtInLastMonth)
3. Computes four component scores (all in [0, 1]):
     - stars_score         : normalised star rating
     - review_score        : log-normalised review count
     - popularity_score    : log-normalised boughtInLastMonth
     - bestseller_bonus    : binary flag converted to float
4. Computes a composite quality_score (documented formula below)
5. Classifies each product into a price tier (Budget / Mid-range / Premium)
   independently per subcategory using per-subcategory quantile boundaries
6. Extracts a best-effort brand name from the product title
7. Writes generated/scored_products.csv with all original columns plus:
     stars_score, review_score, popularity_score, bestseller_bonus,
     quality_score, price_numeric, price_tier, brand

WHAT THIS SCRIPT DOES NOT DO
-----------------------------
- No product selection or deduplication
- No catalog output
- No embedding generation

QUALITY SCORE FORMULA
---------------------
quality_score = (
    0.40 * stars_score
  + 0.30 * review_score
  + 0.20 * popularity_score
  + 0.10 * bestseller_bonus
)

Weights rationale:
  - stars_score (0.40)     : primary intrinsic quality signal.
  - review_score (0.30)    : social proof — more reviews = more trustworthy rating.
                             Log-normalised so a product with 50k reviews doesn't
                             completely dominate one with 5k.
  - popularity_score (0.20): recent purchase momentum (boughtInLastMonth).
                             Present for ~36% of products; zero-filled for the rest.
  - bestseller_bonus (0.10): Amazon's own editorial signal; additive, not dominant.

All four components are independently normalised to [0, 1] before weighting so
the final quality_score is always in [0, 1].

PRICE TIER BOUNDARIES
---------------------
Computed independently per subcategory using the 33rd and 67th percentiles
of price_numeric within that subcategory.

  Budget    : price <= p33
  Mid-range : p33 < price <= p67
  Premium   : price > p67

Products with missing/zero price receive price_tier = "Unknown".

BRAND EXTRACTION
----------------
Heuristic: the brand is taken as the first token of the title that:
  - does not look like a generic descriptor (inch, pack, set, for, with, …)
  - does not look like a number or size string
  - has at least 2 characters
Falls back to the first title word if nothing better is found.
This is intentionally simple — the goal is rough brand diversity grouping,
not perfect entity extraction.

RUN FROM PROJECT ROOT
---------------------
    python backend/scripts/score_products.py

Input:  generated/category_mapping.csv
Output: generated/scored_products.csv
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT         = Path(__file__).resolve().parent.parent.parent
INPUT_CSV    = ROOT / "generated" / "category_mapping.csv"
OUTPUT_CSV   = ROOT / "generated" / "scored_products.csv"

# ---------------------------------------------------------------------------
# Score weights  (must sum to 1.0)
# ---------------------------------------------------------------------------
W_STARS      = 0.40
W_REVIEWS    = 0.30
W_POPULARITY = 0.20
W_BESTSELLER = 0.10

assert abs(W_STARS + W_REVIEWS + W_POPULARITY + W_BESTSELLER - 1.0) < 1e-9

# ---------------------------------------------------------------------------
# Star rating normalisation parameters
# ---------------------------------------------------------------------------
STARS_MIN = 1.0
STARS_MAX = 5.0

# ---------------------------------------------------------------------------
# Log-normalisation ceiling  (products above this value get score ~1.0)
# These are soft caps — actual ceiling is max(observed, cap) so a single
# runaway value doesn't compress everyone else to near-zero.
# ---------------------------------------------------------------------------
REVIEW_LOG_CAP    = np.log1p(100_000)   # ~11.5  (100k reviews → score ≈ 1.0)
BOUGHT_LOG_CAP    = np.log1p(10_000)    # ~9.2   (10k bought/month → score ≈ 1.0)

# ---------------------------------------------------------------------------
# Price tier quantile boundaries (applied per subcategory)
# ---------------------------------------------------------------------------
TIER_LOW_Q  = 0.33   # Budget / Mid-range boundary
TIER_HIGH_Q = 0.67   # Mid-range / Premium boundary

# ---------------------------------------------------------------------------
# Generic words to skip during brand extraction
# ---------------------------------------------------------------------------
_GENERIC_WORDS = frozenset({
    "the", "a", "an", "for", "with", "by", "in", "and", "or", "of",
    "new", "pack", "set", "lot", "box", "bag", "kit", "bundle",
    "inch", "in.", "mm", "cm", "ft", "oz", "lb", "lbs", "ml", "l",
    "piece", "pieces", "count", "pk", "ct", "qty",
    "black", "white", "gray", "grey", "blue", "red", "green", "silver",
    "gold", "pink", "purple", "brown", "orange", "yellow", "clear",
    "large", "small", "medium", "xl", "xxl", "mini", "pro", "plus",
    "max", "ultra", "premium", "deluxe", "basic", "classic", "standard",
    "compatible", "replacement", "universal", "wireless", "rechargeable",
    "portable", "adjustable", "foldable", "waterproof", "heavy", "duty",
    "high", "quality", "best", "top", "great", "good", "easy",
    "2", "3", "4", "5", "6", "10", "12",
})

_SIZE_PATTERN = re.compile(r'^\d+(\.\d+)?["\']?$')


def extract_brand(title: str) -> str:
    """
    Return a best-effort brand token from a product title.

    Strategy:
    1. Try to find the first capitalised (or all-caps) word that is not a
       generic descriptor or size string.
    2. Fall back to the first word of the title (strip punctuation).
    3. Truncate at 30 chars to avoid storing full titles.
    """
    if not title or not title.strip():
        return "Unknown"

    tokens = title.split()
    for tok in tokens:
        clean = re.sub(r"[^A-Za-z0-9&'\-]", "", tok)
        if not clean or len(clean) < 2:
            continue
        if _SIZE_PATTERN.match(clean):
            continue
        if clean.lower() in _GENERIC_WORDS:
            continue
        # Accept if first letter is uppercase or entire token is uppercase/mixed
        if clean[0].isupper():
            return clean[:30]

    # Fallback: just strip and return first token
    fallback = re.sub(r"[^A-Za-z0-9&'\-]", "", tokens[0]) if tokens else "Unknown"
    return fallback[:30] if fallback else "Unknown"


# ---------------------------------------------------------------------------
# Scoring helpers
# ---------------------------------------------------------------------------

def normalise_stars(series: pd.Series) -> pd.Series:
    """Map [1.0, 5.0] → [0.0, 1.0].  Missing → 0.0."""
    s = pd.to_numeric(series, errors="coerce").fillna(0.0).clip(STARS_MIN, STARS_MAX)
    return (s - STARS_MIN) / (STARS_MAX - STARS_MIN)


def log_normalise(series: pd.Series, log_cap: float) -> pd.Series:
    """
    Log1p-normalise a count series.

    score = log1p(x) / max(log_cap, global_log_max)

    Using max(log_cap, global_log_max) ensures the scale is driven by
    the configured cap, not a single outlier product.
    """
    numeric = pd.to_numeric(series, errors="coerce").fillna(0.0).clip(lower=0.0)
    log_vals = np.log1p(numeric)
    effective_cap = max(log_cap, float(log_vals.max()) if len(log_vals) > 0 else log_cap)
    if effective_cap == 0:
        return pd.Series(0.0, index=series.index)
    return (log_vals / effective_cap).clip(0.0, 1.0)


def compute_quality_score(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add component score columns and composite quality_score to df in-place.
    Returns the same dataframe.
    """
    df["stars_score"]      = normalise_stars(df["stars"])
    df["review_score"]     = log_normalise(df["reviews"],          REVIEW_LOG_CAP)
    df["popularity_score"] = log_normalise(df["boughtInLastMonth"], BOUGHT_LOG_CAP)
    df["bestseller_bonus"] = (
        df["isBestSeller"]
        .astype(str)
        .str.strip()
        .str.lower()
        .map({"true": 1.0, "1": 1.0})
        .fillna(0.0)
    )

    df["quality_score"] = (
        W_STARS      * df["stars_score"]
      + W_REVIEWS    * df["review_score"]
      + W_POPULARITY * df["popularity_score"]
      + W_BESTSELLER * df["bestseller_bonus"]
    ).round(6)

    return df


def assign_price_tiers(df: pd.DataFrame) -> pd.DataFrame:
    """
    Classify products into Budget / Mid-range / Premium per subcategory.
    Adds columns: price_numeric, price_tier.
    """
    df["price_numeric"] = pd.to_numeric(df["price"], errors="coerce")

    tiers = pd.Series("Unknown", index=df.index, dtype=str)

    for subcat, group in df.groupby("subcategory"):
        valid = group["price_numeric"].dropna()
        valid = valid[valid > 0]
        if len(valid) < 3:
            # Not enough data for quantile split — label all as Mid-range
            tiers.loc[group.index] = "Mid-range"
            continue

        p33 = valid.quantile(TIER_LOW_Q)
        p67 = valid.quantile(TIER_HIGH_Q)

        prices = group["price_numeric"]
        tiers.loc[group.index[prices.isna() | (prices <= 0)]]          = "Unknown"
        tiers.loc[group.index[prices.notna() & (prices > 0) & (prices <= p33)]] = "Budget"
        tiers.loc[group.index[prices.notna() & (prices > p33) & (prices <= p67)]] = "Mid-range"
        tiers.loc[group.index[prices.notna() & (prices > p67)]]         = "Premium"

    df["price_tier"] = tiers
    return df


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main() -> None:
    print("=" * 60)
    print("score_products.py")
    print("=" * 60)

    # 1. Load mapped products
    print(f"\n[1] Loading {INPUT_CSV} …")
    df = pd.read_csv(INPUT_CSV, dtype=str, low_memory=False)
    df = df.fillna("")
    total = len(df)
    print(f"    {total:,} rows loaded")
    print(f"    Columns: {list(df.columns)}")

    # 2. Quality scores
    print("\n[2] Computing quality scores …")
    df = compute_quality_score(df)

    q = df["quality_score"]
    print(f"    quality_score stats:")
    print(f"      min={q.min():.4f}  p10={q.quantile(0.10):.4f}  "
          f"p25={q.quantile(0.25):.4f}  median={q.median():.4f}  "
          f"p75={q.quantile(0.75):.4f}  p90={q.quantile(0.90):.4f}  "
          f"max={q.max():.4f}")

    stars_zero = (df["stars_score"] == 0).sum()
    review_zero = (df["review_score"] == 0).sum()
    pop_zero = (df["popularity_score"] == 0).sum()
    bs_true = (df["bestseller_bonus"] == 1.0).sum()
    print(f"\n    Component coverage:")
    print(f"      stars_score    > 0 : {total - stars_zero:>9,}  ({(total-stars_zero)/total*100:.1f}%)")
    print(f"      review_score   > 0 : {total - review_zero:>9,}  ({(total-review_zero)/total*100:.1f}%)")
    print(f"      popularity     > 0 : {total - pop_zero:>9,}  ({(total-pop_zero)/total*100:.1f}%)")
    print(f"      bestseller=True    : {bs_true:>9,}  ({bs_true/total*100:.1f}%)")

    # 3. Price tiers
    print("\n[3] Computing per-subcategory price tiers …")
    df = assign_price_tiers(df)

    tier_counts = df["price_tier"].value_counts()
    print(f"    Price tier distribution:")
    for tier, cnt in tier_counts.items():
        print(f"      {tier:<12}: {cnt:>9,}  ({cnt/total*100:.1f}%)")

    # 4. Brand extraction
    print("\n[4] Extracting brands …")
    df["brand"] = df["title"].apply(extract_brand)
    brand_count = df["brand"].nunique()
    top_brands = df["brand"].value_counts().head(15)
    print(f"    Distinct brands detected: {brand_count:,}")
    print(f"    Top 15 brands by product count:")
    for brand, cnt in top_brands.items():
        print(f"      {brand:<30}: {cnt:>8,}")

    # 5. Per-subcategory quality score summary
    print("\n[5] Quality score stats per major category:")
    cat_stats = (
        df.groupby("major_category")["quality_score"]
        .agg(["count", "mean", "median", "max"])
        .sort_values("count", ascending=False)
        .round(4)
    )
    print(f"    {'Major Category':<28}  {'Count':>8}  {'Mean':>7}  {'Median':>8}  {'Max':>7}")
    print("    " + "-" * 62)
    for major, row in cat_stats.iterrows():
        print(f"    {major:<28}  {int(row['count']):>8,}  {row['mean']:>7.4f}  "
              f"{row['median']:>8.4f}  {row['max']:>7.4f}")

    # 6. Write output
    print(f"\n[6] Writing {OUTPUT_CSV} …")
    out_cols = [
        "asin", "title", "major_category", "subcategory",
        "brand", "price_numeric", "price_tier",
        "stars", "reviews", "isBestSeller", "boughtInLastMonth",
        "stars_score", "review_score", "popularity_score",
        "bestseller_bonus", "quality_score",
        "productURL", "category_id", "category_name",
    ]
    # Keep only columns that exist (guard against schema drift)
    out_cols = [c for c in out_cols if c in df.columns or c in {
        "stars_score", "review_score", "popularity_score",
        "bestseller_bonus", "quality_score", "price_numeric",
        "price_tier", "brand"
    }]
    df[out_cols].to_csv(OUTPUT_CSV, index=False)
    print(f"    Written {len(df):,} rows → {OUTPUT_CSV}")
    print("\nDone.")


if __name__ == "__main__":
    main()
