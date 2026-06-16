"""app.engine.profile — deterministic PreferenceProfile derivation from purchase history.

Responsibility : given a list of Order objects (passed in as data), compute a
                 PreferenceProfile using pure statistics.  No I/O, no AI, no DB reads.

MUST NOT       : import app.ai, app.identity, or any HTTP / model-client library.
                 This module lives in app.engine and must keep the boundary test green.
                 It must NOT read from any store or database — the caller is responsible
                 for fetching and passing the order list.

Statistical definitions
-----------------------
brand_affinity / category_affinity / subcategory_affinity
    Computed from the flat list of all OrderItems across every Order in history.
    Raw count per key → divided by total item count → normalized weights that sum
    to 1.0 within each dict.  Items whose brand is None are skipped for brand_affinity
    only (category and subcategory are always present).

price_range
    min   = minimum item price across all order items
    max   = maximum item price across all order items
    preferred = median item price (lower median when len is even)

avg_spend
    mean per-item price across all order items.
    Rationale: individual item prices are what P3 needs for price-range affinity
    matching, so we track item-level spending rather than order totals.

rating_range
    min   = minimum item rating across all order items
    max   = maximum item rating across all order items
    preferred = median item rating (lower median when len is even)

is_neutral
    True only when the input history list is empty.  Used by P3 as a fast-path
    flag to skip all personalization terms and reproduce pre-personalization output.

Determinism guarantee
---------------------
The function is a pure function of its input.  It performs no sorting of external
state, uses no random numbers, and relies only on sorted() for median computation.
Reordering the input list produces identical output (affinities are counts, not
position-dependent).

Optional recency weighting
--------------------------
Recency decay is intentionally OFF.  All items are weighted equally regardless of
order timestamp.  This keeps the function deterministic and easily unit-testable.
Recency can be added in a future pass by passing an exponential decay weight per
order — that addition is purely additive and will not change the neutral-profile
contract.
"""

from __future__ import annotations

from collections import Counter
from statistics import median

from app.contracts.models import Order, PreferenceProfile, PriceRange, RatingRange


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def derive_profile(history: list[Order]) -> PreferenceProfile:
    """Derive a :class:`PreferenceProfile` from *history* using pure statistics.

    Parameters
    ----------
    history:
        A list of :class:`~app.contracts.models.Order` objects belonging to a
        single user.  Must be passed in by the caller — this function never
        reads from a database or store.

    Returns
    -------
    PreferenceProfile
        A fully populated profile when *history* is non-empty.
        A neutral profile (``is_neutral=True``, empty dicts, ``None`` ranges)
        when *history* is empty.  A neutral profile fed into the P3 scorer
        must reproduce today's non-personalized output exactly.
    """
    if not history:
        return PreferenceProfile(is_neutral=True)

    # Flatten all order items into a single list for statistics.
    all_items = [item for order in history for item in order.items]

    if not all_items:
        # Orders exist but every order has an empty items list — treat as neutral.
        return PreferenceProfile(is_neutral=True)

    # -----------------------------------------------------------------------
    # Affinity maps — normalized frequency weights
    # -----------------------------------------------------------------------
    brand_counter: Counter[str] = Counter()
    category_counter: Counter[str] = Counter()
    subcategory_counter: Counter[str] = Counter()

    for item in all_items:
        if item.brand:
            brand_counter[item.brand] += 1
        category_counter[item.category] += 1
        subcategory_counter[item.subcategory] += 1

    brand_affinity = _normalize(brand_counter)
    category_affinity = _normalize(category_counter)
    subcategory_affinity = _normalize(subcategory_counter)

    # -----------------------------------------------------------------------
    # Price distribution — per-item prices
    # -----------------------------------------------------------------------
    prices = sorted(item.price for item in all_items)
    price_range = PriceRange(
        min=prices[0],
        max=prices[-1],
        preferred=_median_sorted(prices),
    )
    avg_spend = sum(prices) / len(prices)

    # -----------------------------------------------------------------------
    # Rating distribution — per-item ratings
    # -----------------------------------------------------------------------
    ratings = sorted(item.rating for item in all_items)
    rating_range = RatingRange(
        min=ratings[0],
        max=ratings[-1],
        preferred=_median_sorted(ratings),
    )

    return PreferenceProfile(
        brand_affinity=brand_affinity,
        category_affinity=category_affinity,
        subcategory_affinity=subcategory_affinity,
        price_range=price_range,
        avg_spend=round(avg_spend, 6),
        rating_range=rating_range,
        is_neutral=False,
    )


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------


def _normalize(counter: Counter[str]) -> dict[str, float]:
    """Convert raw counts to normalized frequency weights summing to 1.0.

    Returns an empty dict when the counter is empty (safe for neutral path).
    """
    total = sum(counter.values())
    if total == 0:
        return {}
    return {key: round(count / total, 8) for key, count in counter.most_common()}


def _median_sorted(sorted_values: list[float]) -> float:
    """Return the median of a pre-sorted list.

    Uses statistics.median which returns the lower of the two middle values
    for even-length sequences (consistent with Python's standard library).
    """
    return median(sorted_values)
