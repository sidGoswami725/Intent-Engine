"""app.engine.recommendations — deterministic personalized recommendation generator.

Responsibility : given a user's PreferenceProfile and the in-memory catalog,
                 synthesize a recommendation bundle WITHOUT calling any LLM.

MUST NOT       : import app.ai, call any model, or contain non-deterministic logic.
                 This module uses only the existing engine pipeline.

Two paths
---------
1. Neutral / cold-start profile (profile.is_neutral == True):
     → Fallback: find the top-rated in-stock products across the full catalog.
       Sort: rating DESC, review_count DESC, id ASC (stable tie-break).
       Take the top 5 and build a minimal Bundle + DecisionTrace.
       Bundle header: "Popular picks"

2. Personalized profile (profile.is_neutral == False):
     → Top category from profile.category_affinity
       a. If a static template_id maps from that category: build an IntentSpec
          with template_id in attributes and call assemble() so scoring +
          personalization_reasons are populated correctly.
       b. If no template maps: call _category_filtered_bundle() to pick the
          top 5 category-matched, profile-weighted products directly.
       → If assemble() raises any exception fall back to _category_filtered_bundle().

In both cases a DecisionTrace is always emitted (INV-06).
"""

from __future__ import annotations

import uuid

from app.contracts.models import (
    BundleTotals,
    Bundle,
    Constraints,
    DecisionTrace,
    IntentSpec,
    PreferenceProfile,
    Product,
    SelectedItem,
)
from app.engine.assembler import assemble


# ---------------------------------------------------------------------------
# Category → static template_id mapping
# ---------------------------------------------------------------------------

_CATEGORY_TO_TEMPLATE: dict[str, str] = {
    "outdoor_sports":   "kit_running",
    "travel_bags":      "kit_travel",
    "audio_video":      "kit_podcast",
    "content_creation": "kit_content_creation",
    "kitchen":          "kit_meal_prep",
    "grocery":          "snacks_kit",
}


# ---------------------------------------------------------------------------
# Fallback: top-rated in-stock products across the full catalog
# ---------------------------------------------------------------------------

def _fallback_bundle(catalog: list[Product]) -> Bundle:
    """Return a 'Popular picks' bundle of top-rated in-stock products.

    Sort order: rating DESC, review_count DESC, id ASC (deterministic).
    Takes the top 5 available products.
    """
    in_stock = [
        p for p in catalog
        if p.availability in ("in_stock", "limited")
    ]
    ranked = sorted(
        in_stock,
        key=lambda p: (-p.rating, -p.review_count, p.id),
    )
    top5 = ranked[:5]

    if not top5:
        # Empty catalog edge case — return an empty bundle
        intent_id = str(uuid.uuid4())
        trace = DecisionTrace(
            intent_id=intent_id,
            selected=[],
            rejected=[],
            totals=BundleTotals(price=0.0, delivery_eta_min=0),
            constraints_satisfied=[],
            time_ms=0.0,
        )
        return Bundle(
            bundle_id=str(uuid.uuid4()),
            intent_id=intent_id,
            items=[],
            total_price=0.0,
            trace=trace,
            explanation="No products available.",
        )

    intent_id = str(uuid.uuid4())
    total_price = round(sum(p.price for p in top5), 2)
    max_eta = max(p.delivery_eta_min for p in top5)

    selected = [
        SelectedItem(
            slot=f"item_{i+1}",
            sku=p.id,
            score=round(p.rating / 5.0, 6),
            reasons=["highly rated", "popular"],
            personalization_reasons=[],
        )
        for i, p in enumerate(top5)
    ]

    trace = DecisionTrace(
        intent_id=intent_id,
        selected=selected,
        rejected=[],
        totals=BundleTotals(
            price=total_price,
            budget=None,
            delivery_eta_min=max_eta,
            budget_exceeded=False,
        ),
        constraints_satisfied=["top-rated in-stock"],
        time_ms=0.0,
    )

    return Bundle(
        bundle_id=str(uuid.uuid4()),
        intent_id=intent_id,
        items=top5,
        total_price=total_price,
        trace=trace,
        explanation=None,
    )


# ---------------------------------------------------------------------------
# Category-filtered, profile-weighted bundle (no LLM, no assembler)
# ---------------------------------------------------------------------------

def _category_filtered_bundle(
    catalog: list[Product],
    profile: PreferenceProfile,
    category: str,
) -> Bundle:
    """Build a bundle from products in `category`, scored by profile affinity.

    Scoring formula per product:
        base      = p.rating / 5.0
        subcat    += profile.subcategory_affinity.get(p.subcategory, 0) * 0.5
        price_fit += (1 - min(p.price / max(avg_spend/2, 1), 1)) * 0.2

    Filters to in_stock / limited, sorts descending, takes top 5.
    Populates personalization_reasons based on profile matches.
    """
    avg_spend = getattr(profile, "avg_spend", None) or 50.0
    subcat_aff = profile.subcategory_affinity or {}

    candidates = [
        p for p in catalog
        if p.category == category and p.availability in ("in_stock", "limited")
    ]

    def _score(p: Product) -> float:
        base = p.rating / 5.0
        sub_w = subcat_aff.get(p.subcategory, 0.0) * 0.5
        price_norm = min(p.price / max(avg_spend / 2.0, 1.0), 1.0)
        price_fit = (1.0 - price_norm) * 0.2
        return base + sub_w + price_fit

    ranked = sorted(candidates, key=_score, reverse=True)
    top5 = ranked[:5]

    if not top5:
        return _fallback_bundle(catalog)

    intent_id = str(uuid.uuid4())
    total_price = round(sum(p.price for p in top5), 2)
    max_eta = max(p.delivery_eta_min for p in top5)

    selected = []
    for i, p in enumerate(top5):
        p_reasons: list[str] = []
        if subcat_aff.get(p.subcategory, 0) > 0:
            p_reasons.append(f"matches your {p.subcategory} history")
        if p.rating >= 4.5:
            p_reasons.append(f"highly rated ({p.rating:.1f}★)")
        if p.price <= avg_spend:
            p_reasons.append(f"within your typical spend (${avg_spend:.0f})")
        selected.append(SelectedItem(
            slot=f"item_{i+1}",
            sku=p.id,
            score=round(_score(p), 6),
            reasons=[f"top-rated ({p.rating:.1f}★ out of 5)", f"well-priced (${p.price:.2f})"],
            personalization_reasons=p_reasons,
        ))

    trace = DecisionTrace(
        intent_id=intent_id,
        selected=selected,
        rejected=[],
        totals=BundleTotals(
            price=total_price,
            budget=None,
            delivery_eta_min=max_eta,
            budget_exceeded=False,
        ),
        constraints_satisfied=[f"category: {category}", "top-rated in-stock"],
        time_ms=0.0,
    )

    return Bundle(
        bundle_id=str(uuid.uuid4()),
        intent_id=intent_id,
        items=top5,
        total_price=total_price,
        trace=trace,
        explanation=None,
    )


# ---------------------------------------------------------------------------
# Personalized path: synthesize intent from top category affinity
# ---------------------------------------------------------------------------

def _personalized_bundle(
    catalog: list[Product],
    templates: list,
    profile: PreferenceProfile,
) -> Bundle:
    """Run the existing assembler with a synthesized IntentSpec from profile data.

    No LLM is called.  The IntentSpec is built deterministically from the
    profile's top category / subcategory affinities.

    Uses _CATEGORY_TO_TEMPLATE to find a static template_id when available.
    Falls back to _category_filtered_bundle() when no template maps or when
    assemble() raises any exception.
    """
    # Pick top category (highest affinity weight)
    top_category = max(
        profile.category_affinity,
        key=lambda k: profile.category_affinity[k],
    )

    # Pick top subcategory within that category (or any if none match)
    top_subcat = ""
    if profile.subcategory_affinity:
        top_subcat = max(
            profile.subcategory_affinity,
            key=lambda k: profile.subcategory_affinity[k],
        )

    # Try to get a static template_id for this category
    template_id = _CATEGORY_TO_TEMPLATE.get(top_category)

    if template_id is None:
        # No template available — use direct category-filtered bundle
        return _category_filtered_bundle(catalog, profile, top_category)

    raw_input = f"recommended {top_category} items based on your history"
    if top_subcat:
        raw_input = f"recommended {top_subcat} and {top_category} items based on your history"

    attributes: dict = {
        "recommendation": True,
        "top_category": top_category,
        "top_subcategory": top_subcat,
        "template_id": template_id,
    }

    spec = IntentSpec(
        intent_id=str(uuid.uuid4()),
        source="typed",
        raw_input=raw_input,
        goal_type="kit",
        category=top_category,
        attributes=attributes,
        constraints=Constraints(),
    )

    try:
        bundle = assemble(
            spec,
            catalog,
            templates,
            semantic_pool=None,
            runtime_template=None,
            profile=profile,
            catalog_index=None,
        )
        return bundle
    except Exception:  # noqa: BLE001
        # If assembly fails for any reason (no templates match, etc.),
        # fall back gracefully to the category-filtered path.
        return _category_filtered_bundle(catalog, profile, top_category)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate(
    catalog: list[Product],
    templates: list,
    profile: PreferenceProfile,
) -> Bundle:
    """Generate a recommendation Bundle for the given profile.

    Parameters
    ----------
    catalog:
        Full in-memory product catalog.
    templates:
        In-memory bundle templates list.
    profile:
        The user's derived PreferenceProfile.  When neutral (cold-start or
        guest), a popular-picks bundle is returned.

    Returns
    -------
    Bundle
        Always returns a Bundle with a populated DecisionTrace.
        No LLM is called — this function is fully deterministic.
    """
    if profile.is_neutral:
        return _fallback_bundle(catalog)

    return _personalized_bundle(catalog, templates, profile)
