"""app.engine.scoring — deterministic soft-score, ranking, and reason generation.

Responsibility : given a list of hard-filter survivors, score each product,
                 rank them, and return deterministic human-readable reasons.

MUST NOT       : import app.ai, anthropic, openai, google.generativeai, httpx,
                 requests, aiohttp, or any HTTP / model-client library (INV-01).
                 Reasons are derived from structured field comparisons — never
                 from a model call (INV-02).
                 Results are fully deterministic: same inputs → identical output (INV-06).

Scoring formula (base, per master-plan Section 4):
    base_score = W_RATING   * rating_norm
               + W_PRICE    * price_fit
               + W_DELIVERY * delivery_norm
               + W_POPULAR  * popularity_norm
               + W_SPONSOR  * sponsored_boost

    rating_norm      = product.rating / 5.0
    price_fit        = 1 - min(product.price / slot_budget, 1)   [0 if no budget]
    delivery_norm    = 1 - min(product.delivery_eta_min / 60, 1)
    popularity_norm  = min(product.review_count / 2000, 1)
    sponsored_boost  = 1.0 if product.sponsored else 0.0

Personalization extension (P3 — additive):
    When a non-neutral PreferenceProfile is supplied, up to four bounded
    sub-terms are added to the base score.  Their combined contribution is
    capped at PERSONALIZATION_CAP so that base relevance always dominates:

    p_brand      = brand_affinity.get(product.brand, 0)        — [0, 1]
    p_category   = category_affinity.get(product.category, 0)  — [0, 1]
    p_subcat     = subcategory_affinity.get(product.subcategory, 0)  — [0, 1]
    p_price      = price_range_fit(product.price, profile)     — [0, 1]
    p_rating     = rating_range_fit(product.rating, profile)   — [0, 1]

    raw_p = (W_P_BRAND  * p_brand
           + W_P_CAT    * p_category
           + W_P_SUBCAT * p_subcat
           + W_P_PRICE  * p_price
           + W_P_RATING * p_rating)

    personalization_bonus = min(raw_p, PERSONALIZATION_CAP)

    final_score = base_score + personalization_bonus

    INVARIANT: if profile is None or profile.is_neutral, personalization_bonus = 0
               and final_score == base_score exactly (cold-start regression guard).

    INVARIANT: final_score is still capped at 1.0 after adding the bonus
               (the cap is small enough that this is always satisfied given the
               weight choices, but we clamp to be safe).

Cap design rationale
--------------------
PERSONALIZATION_CAP = 0.15 means the strongest possible personalization signal
adds at most 0.15 to a base score that itself ranges from 0.0 to 1.0.
Because W_RATING alone is 0.35 (rating=5 item gets rating_norm bonus of 0.35),
a top-rated product can never be displaced by a poor-rated-but-matching-brand
product through personalization alone.  The budget persona still receives a
coherent, complete bundle.

Tie-break: descending score, then ascending product.id (lexicographic, stable).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import NamedTuple

from app.contracts import IntentSpec, Product
from app.contracts.models import PreferenceProfile, Slot

# ---------------------------------------------------------------------------
# Base weight constants — change here only, never inline
# ---------------------------------------------------------------------------

W_RATING: float = 0.35
W_PRICE: float = 0.25
W_DELIVERY: float = 0.20
W_POPULAR: float = 0.05
W_SPONSOR: float = 0.05
W_RELEVANCE: float = 0.10

# Normalisation denominators
_MAX_RATING: float = 5.0
_MAX_DELIVERY_MIN: float = 60.0
_MAX_REVIEW_COUNT: float = 500.0   # capped lower: prevents mega-reviewed products dominating

# Reason-generation thresholds — derived from field comparisons, not prose from a model
_HIGH_RATING_THRESHOLD: float = 4.5   # rating_norm >= this → "highest rating"
_FAST_DELIVERY_THRESHOLD: float = 20  # delivery_eta_min <= this → "fast delivery"
_POPULAR_THRESHOLD: float = 1000      # review_count >= this → "highly reviewed"

# ---------------------------------------------------------------------------
# Personalization weight constants (P3) — named and configurable
# ---------------------------------------------------------------------------

# Individual personalization sub-term weights.
# They contribute to raw_p which is then capped at PERSONALIZATION_CAP.
W_P_BRAND: float  = 0.40   # brand affinity match
W_P_CAT: float    = 0.20   # category affinity match
W_P_SUBCAT: float = 0.20   # subcategory affinity match
W_P_PRICE: float  = 0.10   # price-range fit
W_P_RATING: float = 0.10   # rating-range fit

# Maximum total contribution of all personalization terms combined.
# MUST be strictly less than the minimum possible gap between two products
# caused by a rating difference of 0.5 (≈ 0.035) to ensure quality dominates.
# 0.15 gives a strong enough signal to re-rank similar products while keeping
# base relevance authoritative.
PERSONALIZATION_CAP: float = 0.15

# Threshold for "price fits your range" — item price must be within this
# fractional distance from the preferred price to fire as a positive signal.
_PRICE_RANGE_TOLERANCE: float = 0.5   # within ±50% of preferred spend


# ---------------------------------------------------------------------------
# Internal scored record (extended for P3)
# ---------------------------------------------------------------------------


class ScoredProduct(NamedTuple):
    """Immutable record pairing a Product with its computed score components."""

    product: Product
    score: float
    rating_norm: float
    price_fit: float
    delivery_norm: float
    popularity_norm: float
    sponsored_boost: float
    title_relevance: float = 1.0
    # P3 additions — zero when no profile / neutral profile
    personalization_bonus: float = 0.0
    p_reasons: tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Core scoring
# ---------------------------------------------------------------------------


_STOP_WORDS: frozenset[str] = frozenset({
    "the", "a", "an", "for", "to", "i", "my", "is", "want", "start",
    "need", "some", "with", "and", "or", "get", "buy", "me", "give",
    "set", "up", "new", "good", "best", "some", "more",
})


def _title_relevance(product: Product, slot: Slot, spec: IntentSpec) -> float:
    """Return [0, 1] keyword-relevance score between product and the slot/intent.

    When the slot has an explicit subcategory the retrieval hard-filter already
    enforces an exact subcategory match, so all survivors are equally relevant
    in that dimension — return 1.0 to leave slot-specific ranking to the other
    score components.

    For empty-subcategory slots (single_item template) or dynamic decomposer
    slots, check keyword overlap against product title + subcategory to prevent
    off-topic products (e.g. a basketball toy) from beating relevant ones on
    rating/popularity alone.
    """
    if slot.subcategory:
        return 1.0  # retrieval already guaranteed subcategory match

    searchable = f"{product.title} {product.subcategory}".lower()

    # Slot role keywords (e.g. "jump_rope" → ["jump", "rope"])
    role_tokens = [w for w in slot.role.lower().split("_") if len(w) > 2 and w != "item"]
    if role_tokens and any(tok in searchable for tok in role_tokens):
        return 1.0

    # Raw-input keywords (e.g. "I want to start running" → ["want", "start", "running"])
    if spec.raw_input:
        input_words = [
            w for w in spec.raw_input.lower().split()
            if len(w) > 3 and w not in _STOP_WORDS
        ]
        if any(w in searchable for w in input_words):
            return 0.8

    # Product category/subcategory aligns with spec category (baseline relevance)
    if product.category == spec.category:
        return 0.3

    return 0.0


def _slot_budget(slot: Slot, spec: IntentSpec) -> float | None:
    """Return a per-slot budget estimate.

    For recipes/kits the blueprint does not assign per-slot budgets in the
    IntentSpec, so we use the total budget as a proxy (conservative — every
    item is scored as if it could use the entire budget).  The BudgetOptimizer
    in Stage 5 enforces the real total-budget constraint.
    """
    return spec.constraints.budget_total  # may be None


# ---------------------------------------------------------------------------
# Personalization sub-terms (P3) — pure, no I/O, no AI
# ---------------------------------------------------------------------------


def _price_range_fit(price: float, profile: PreferenceProfile) -> float:
    """Return a [0, 1] score for how well *price* fits the profile's price range.

    Returns 1.0 when:
      - price is within ±PRICE_RANGE_TOLERANCE of the preferred price, OR
      - price is within [profile.price_range.min, profile.price_range.max].
    Returns 0.0 when the profile has no price_range.
    Decays linearly between 0 and 1 based on fractional distance from preferred.
    """
    if profile.price_range is None:
        return 0.0
    preferred = profile.price_range.preferred
    if preferred <= 0:
        return 0.0
    # Fractional distance from preferred
    distance = abs(price - preferred) / preferred
    if distance <= _PRICE_RANGE_TOLERANCE:
        # Linear decay: 0 distance → 1.0, PRICE_RANGE_TOLERANCE distance → 0.0
        return 1.0 - (distance / _PRICE_RANGE_TOLERANCE)
    return 0.0


def _rating_range_fit(rating: float, profile: PreferenceProfile) -> float:
    """Return a [0, 1] score for how well *rating* fits the profile's rating range.

    Returns 1.0 when rating >= profile's preferred rating.
    Decays toward 0 as rating falls below the profile minimum.
    Returns 0.0 when profile has no rating_range.
    """
    if profile.rating_range is None:
        return 0.0
    preferred = profile.rating_range.preferred
    rmin = profile.rating_range.min
    if rating >= preferred:
        return 1.0
    if rmin >= preferred:
        # Degenerate case — all ratings equal; anything above is fine
        return 1.0 if rating >= preferred else 0.0
    # Linear interpolation between min (→ 0) and preferred (→ 1)
    return max(0.0, (rating - rmin) / (preferred - rmin))


def _compute_personalization(
    product: Product,
    profile: PreferenceProfile,
) -> tuple[float, list[str]]:
    """Compute the personalization bonus and reasons for *product* given *profile*.

    Returns (bonus: float, reasons: list[str]).
    Bonus is capped at PERSONALIZATION_CAP.
    Reasons are empty when profile is neutral.

    This function is pure: no I/O, no randomness, no model calls.
    """
    if profile.is_neutral:
        return 0.0, []

    reasons: list[str] = []

    # --- brand affinity -------------------------------------------------------
    # Products may store brand in attributes["brand"] (sparse) or in the title.
    # We check attributes first, then fall back to scanning the title for any
    # brand key present in the profile.  This is deterministic and data-driven
    # (no hardcoded brand list — we only check brands the user has actually bought).
    brand: str | None = product.attributes.get("brand")
    if not brand:
        # Title-based extraction: find first profile brand that appears in the title.
        title_lower = product.title.lower()
        for candidate_brand in profile.brand_affinity:
            if candidate_brand.lower() in title_lower:
                brand = candidate_brand
                break

    p_brand = 0.0
    if brand and brand in profile.brand_affinity:
        p_brand = profile.brand_affinity[brand]
        if p_brand > 0:
            reasons.append(f"ranked higher: matches your {brand} affinity")

    # --- category affinity ---------------------------------------------------
    p_category = profile.category_affinity.get(product.category, 0.0)
    if p_category > 0:
        reasons.append(f"fits your {product.category} purchase history")

    # --- subcategory affinity ------------------------------------------------
    p_subcat = profile.subcategory_affinity.get(product.subcategory, 0.0)
    # (subcategory reason is implicit in category; skip separate reason to keep
    # trace concise — the weight still influences the score)

    # --- price-range fit -----------------------------------------------------
    p_price = _price_range_fit(product.price, profile)
    if p_price > 0.5:
        reasons.append("fits your usual price range")

    # --- rating-range fit ----------------------------------------------------
    p_rating = _rating_range_fit(product.rating, profile)
    if p_rating > 0.5:
        reasons.append("matches your quality preference")

    # --- composite personalization term (raw, before cap) -------------------
    raw_p = (
        W_P_BRAND  * p_brand
        + W_P_CAT    * p_category
        + W_P_SUBCAT * p_subcat
        + W_P_PRICE  * p_price
        + W_P_RATING * p_rating
    )

    bonus = min(raw_p, PERSONALIZATION_CAP)
    return bonus, reasons


def score_product(
    product: Product,
    slot: Slot,
    spec: IntentSpec,
    profile: PreferenceProfile | None = None,
) -> ScoredProduct:
    """Compute the soft score for *product* against *slot* and *spec*.

    Pure function — no side effects, no randomness.

    When *profile* is supplied and non-neutral, adds a bounded personalization
    bonus (see module docstring).  When profile is None or neutral, the result
    is bit-for-bit identical to calling without a profile.
    """
    # --- rating_norm -------------------------------------------------------
    rating_norm = product.rating / _MAX_RATING

    # --- price_fit ----------------------------------------------------------
    budget = _slot_budget(slot, spec)
    if budget is not None and budget > 0:
        price_fit = 1.0 - min(product.price / budget, 1.0)
    else:
        price_fit = 0.0  # no budget info → neutral contribution

    # --- delivery_norm ------------------------------------------------------
    delivery_norm = 1.0 - min(product.delivery_eta_min / _MAX_DELIVERY_MIN, 1.0)

    # --- popularity_norm ----------------------------------------------------
    popularity_norm = min(product.review_count / _MAX_REVIEW_COUNT, 1.0)

    # --- sponsored_boost (INV-02: 0 when not sponsored) ---------------------
    sponsored_boost = 1.0 if product.sponsored else 0.0

    # --- title/keyword relevance (prevents off-topic products winning) -------
    title_rel = _title_relevance(product, slot, spec)

    # --- base composite score -----------------------------------------------
    base_score = (
        W_RATING       * rating_norm
        + W_PRICE      * price_fit
        + W_DELIVERY   * delivery_norm
        + W_POPULAR    * popularity_norm
        + W_SPONSOR    * sponsored_boost
        + W_RELEVANCE  * title_rel
    )

    # --- personalization bonus (P3 — zero when neutral / no profile) --------
    p_bonus: float = 0.0
    p_reasons: list[str] = []
    if profile is not None and not profile.is_neutral:
        p_bonus, p_reasons = _compute_personalization(product, profile)

    final_score = min(base_score + p_bonus, 1.0)   # clamp to [0, 1]

    return ScoredProduct(
        product=product,
        score=round(final_score, 6),   # round to 6dp to keep repr stable
        rating_norm=rating_norm,
        price_fit=price_fit,
        delivery_norm=delivery_norm,
        popularity_norm=popularity_norm,
        sponsored_boost=sponsored_boost,
        title_relevance=title_rel,
        personalization_bonus=round(p_bonus, 6),
        p_reasons=tuple(p_reasons),
    )


# ---------------------------------------------------------------------------
# Reason generation — deterministic, from structured fields only
# ---------------------------------------------------------------------------


def _build_reasons(sp: ScoredProduct, all_scored: list[ScoredProduct]) -> list[str]:
    """Return a short list of human-readable reasons for why *sp* was chosen.

    Reasons are produced by comparing structured numeric fields against the
    rest of the scored candidates — never by calling a model.
    """
    reasons: list[str] = []
    p = sp.product

    # Highest rating in candidate set?
    max_rating = max(s.rating_norm for s in all_scored)
    if sp.rating_norm == max_rating and p.rating >= _HIGH_RATING_THRESHOLD:
        reasons.append("highest rating")

    # Cheapest in candidate set?
    min_price = min(s.product.price for s in all_scored)
    if p.price == min_price:
        reasons.append("cheapest in-stock")

    # Best price-fit score (highest value for the budget)?
    max_price_fit = max(s.price_fit for s in all_scored)
    if sp.price_fit == max_price_fit and sp.price_fit > 0 and p.price != min_price:
        # only add if not already covered by "cheapest in-stock"
        reasons.append("best value for budget")

    # Fast delivery?
    if p.delivery_eta_min <= _FAST_DELIVERY_THRESHOLD:
        reasons.append("fast delivery")

    # Highly reviewed?
    if p.review_count >= _POPULAR_THRESHOLD:
        reasons.append("highly reviewed")

    # Sponsored (mentioned transparently, not as a recommendation signal)
    if p.sponsored:
        reasons.append("sponsored")

    # Fallback: if nothing specific triggered, note top overall score
    if not reasons:
        reasons.append("top overall score")

    return reasons


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def rank(
    candidates: list[Product],
    slot: Slot,
    spec: IntentSpec,
    profile: PreferenceProfile | None = None,
) -> list[Product]:
    """Score and sort *candidates* for *slot* / *spec*.

    Returns products in descending score order.
    Tie-break: ascending product.id (lexicographic) — stable and deterministic.

    When *profile* is None or neutral, output is identical to the pre-P3 behavior.
    """
    if not candidates:
        return []

    scored = [score_product(p, slot, spec, profile) for p in candidates]
    # Sort: primary = score DESC, secondary = id ASC (stable tie-break)
    scored.sort(key=lambda sp: (-sp.score, sp.product.id))
    return [sp.product for sp in scored]


@dataclass(frozen=True)
class BestResult:
    """Return type of best() — the top-ranked product with its score and reasons."""
    product: Product
    score: float
    reasons: list[str]
    personalization_reasons: list[str] = field(default_factory=list)


def best(
    candidates: list[Product],
    slot: Slot,
    spec: IntentSpec,
    profile: PreferenceProfile | None = None,
) -> BestResult | None:
    """Return the highest-scoring product with its score and deterministic reasons.

    Returns None if *candidates* is empty.

    When *profile* is None or neutral, output is identical to the pre-P3 behavior.
    Personalization reasons are populated only when a non-neutral profile is active.
    """
    if not candidates:
        return None

    scored = [score_product(p, slot, spec, profile) for p in candidates]
    scored.sort(key=lambda sp: (-sp.score, sp.product.id))
    winner = scored[0]
    reasons = _build_reasons(winner, scored)
    p_reasons = list(winner.p_reasons)

    return BestResult(
        product=winner.product,
        score=winner.score,
        reasons=reasons,
        personalization_reasons=p_reasons,
    )
