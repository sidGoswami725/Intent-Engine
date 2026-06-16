"""app.engine.assembler — deterministic bundle assembly: the full engine pipeline.

Responsibility : orchestrate retrieval → scoring → slot-filling → compatibility
                 re-check → budget optimisation → DecisionTrace → Bundle.

MUST NOT       : import app.ai, anthropic, openai, google.generativeai, httpx,
                 requests, aiohttp, or any HTTP / model-client library (INV-01).
                 Selection, assembly, and reason generation are fully deterministic
                 code — never delegated to a model (INV-02).
                 Every returned Bundle MUST have a populated .trace (INV-06, INV-07).

Pipeline (per master-plan Sections 1 & 4):
  1. select_template    — goal_type → BundleTemplate rule-based lookup
  2. per slot:
       a. skip if slot.role matches an owned item (spec.owned_items)
       b. candidates_for_slot  (hard filters, Stage 3)
       c. rank + best          (soft score, Stage 4)
       d. record selected / gap in rejected[]
  3. compatibility re-check on the assembled set
  4. budget optimiser — greedy swap of highest-priced non-required slot
  5. build DecisionTrace (always) + Bundle

Semantic retrieval integration (additive, non-breaking)
---------------------------------------------------------
The optional *semantic_pool* parameter allows the caller (api layer) to pass
a pre-filtered candidate list produced by semantic similarity search.  When
provided, each slot's hard-filter step runs on *semantic_pool* first; if that
yields no candidates the slot falls back to the full *catalog* so that nothing
regresses.  Hard filters (compatibility, dietary, availability) ALWAYS execute
AFTER semantic pre-filtering — semantic similarity NEVER bypasses them.
"""

from __future__ import annotations

import time
import uuid

from app.contracts import (
    Bundle,
    BundleTemplate,
    BundleTotals,
    DecisionTrace,
    IntentSpec,
    Product,
    RejectedItem,
    SelectedItem,
)
from app.contracts.models import PreferenceProfile, Slot
from app.engine.catalog_index import CatalogIndex
from app.engine.retrieval import RetrievalResult, candidates_for_slot
from app.engine.scoring import BestResult, best, rank, score_product


# ---------------------------------------------------------------------------
# 1. Template selection
# ---------------------------------------------------------------------------

_GOAL_TYPE_TO_TEMPLATE_TYPE: dict[str, str] = {
    "recipe": "recipe",
    "replacement": "single_item",
    "single_item": "single_item",
    # "kit" is intentionally absent: kit templates require an explicit template_id
    # in spec.attributes so that goal_type="kit" without a template_id always
    # falls through to the decomposer (Prompt 6 dynamic decomposition).
    # Kits with an explicit template_id (e.g. kit_travel, kit_running) still work
    # because the explicit_id branch runs first.
}


def select_template(
    spec: IntentSpec,
    templates: list[BundleTemplate],
) -> BundleTemplate:
    """Rule-based lookup: goal_type → first matching BundleTemplate.

    Matching priority:
      1. If spec.attributes contains a 'template_id' key, use that exact template.
      2. Otherwise, find the first template whose .type matches the goal_type mapping.
         Note: goal_type="kit" is NOT in the mapping — kit requests without an
         explicit template_id always raise ValueError so the decomposer runs.

    Raises ValueError if no matching template is found.
    """
    # Explicit override via attributes
    explicit_id: str | None = spec.attributes.get("template_id")
    if explicit_id:
        for tmpl in templates:
            if tmpl.template_id == explicit_id:
                return tmpl
        raise ValueError(f"Template '{explicit_id}' not found in templates list")

    target_type = _GOAL_TYPE_TO_TEMPLATE_TYPE.get(spec.goal_type)
    if not target_type:
        raise ValueError(
            f"No static template for goal_type='{spec.goal_type}' without an explicit "
            f"template_id. Use spec.attributes['template_id'] to select a static kit "
            f"template, or omit it to trigger dynamic decomposition."
        )

    for tmpl in templates:
        if tmpl.type == target_type:
            return tmpl

    raise ValueError(
        f"No template with type='{target_type}' found for goal_type='{spec.goal_type}'"
    )


# ---------------------------------------------------------------------------
# 2. Owned-item skip logic
# ---------------------------------------------------------------------------

def _slot_is_owned(slot: Slot, owned_items: list[str]) -> bool:
    """Return True if the slot's role or subcategory appears in owned_items.

    Comparison is case-insensitive and matches partial substrings so that
    "olive oil" in owned_items skips the "oil" slot.
    """
    owned_lower = [o.lower() for o in owned_items]
    role_lower = slot.role.lower()
    subcat_lower = slot.subcategory.lower()
    return any(
        role_lower in o or o in role_lower or
        subcat_lower in o or o in subcat_lower
        for o in owned_lower
    )


# ---------------------------------------------------------------------------
# 3 + 4. Slot filling with gap detection
# ---------------------------------------------------------------------------

def _scale_quantity(slot: Slot, servings: int | None, servings_base: int | None) -> float | None:
    """Return the scaled quantity for a slot given actual vs base servings."""
    if slot.qty_per_serving is None:
        return None
    if servings is None or servings_base is None or servings_base == 0:
        return slot.qty_per_serving
    scale = servings / servings_base
    return slot.qty_per_serving * scale


# ---------------------------------------------------------------------------
# 5. Budget optimiser
# ---------------------------------------------------------------------------

def _budget_optimise(
    selected_items: list[tuple[Slot, Product, BestResult]],
    all_candidates: dict[str, list[Product]],   # slot.role → ranked survivors
    budget: float,
    spec: IntentSpec,
    profile: PreferenceProfile | None = None,
) -> tuple[list[tuple[Slot, Product, BestResult]], list[RejectedItem]]:
    """Greedy budget swap (INV-07).

    If total price > budget, repeatedly swap the highest-priced *non-required*
    slot to its next-best (cheaper) candidate.  Stop when within budget or no
    more swaps are possible.

    Returns (updated selected_items, swap_rejections).
    """
    swap_rejections: list[RejectedItem] = []

    def _total() -> float:
        return sum(item[1].price for item in selected_items)

    while _total() > budget:
        # Find the highest-priced non-required slot that has alternatives
        non_required = [
            (i, slot, prod, br)
            for i, (slot, prod, br) in enumerate(selected_items)
            if not slot.required
        ]
        if not non_required:
            break  # all remaining slots are required; cannot swap further

        # Sort by price descending to try the most expensive first
        non_required.sort(key=lambda t: t[2].price, reverse=True)

        swapped = False
        for idx, slot, current_prod, current_br in non_required:
            ranked = all_candidates.get(slot.role, [])
            # Find the best alternative that is cheaper than current
            cheaper = [
                p for p in ranked
                if p.price < current_prod.price and p.id != current_prod.id
            ]
            if not cheaper:
                continue

            # cheaper list is already ranked by score DESC; pick first (best score)
            replacement = cheaper[0]
            scored = score_product(replacement, slot, spec, profile)
            new_br = BestResult(
                product=replacement,
                score=scored.score,
                reasons=["over-budget swap — cheaper alternative"],
                personalization_reasons=[],
            )
            # Record original as rejected due to budget
            swap_rejections.append(RejectedItem(
                slot=slot.role,
                sku=current_prod.id,
                reason=f"over budget: swapped out (${current_prod.price:.2f} "
                       f"→ ${replacement.price:.2f})",
            ))
            selected_items[idx] = (slot, replacement, new_br)
            swapped = True
            break  # re-evaluate total after one swap

        if not swapped:
            break  # no progress possible

    return selected_items, swap_rejections


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def assemble(
    spec: IntentSpec,
    catalog: list[Product],
    templates: list[BundleTemplate],
    semantic_pool: list[Product] | None = None,
    runtime_template: BundleTemplate | None = None,
    profile: PreferenceProfile | None = None,
    catalog_index: CatalogIndex | None = None,
) -> Bundle:
    """Run the full deterministic engine pipeline and return a Bundle.

    The returned Bundle ALWAYS has a populated .trace — every code path builds
    the DecisionTrace before returning (INV-06, INV-07).

    Parameters
    ----------
    spec:
        The canonical IntentSpec produced by an adapter.
    catalog:
        Full in-memory product catalog — used as the fallback when
        *semantic_pool* is None or yields no hard-filter survivors for a slot.
    templates:
        In-memory bundle templates.
    semantic_pool:
        Optional pre-filtered candidate list from semantic retrieval.
        When provided, each slot attempts hard-filtering on *semantic_pool*
        first.  If that yields zero survivors, the slot falls back to the
        full *catalog* so that nothing regresses.
        Hard filters (compatibility, dietary, availability) ALWAYS run on
        whatever pool is used — semantic similarity never bypasses them.
    runtime_template:
        Optional dynamically-generated BundleTemplate produced by the
        decomposer (app.ai.decomposer) when no static template matched.
        When provided, it is used instead of calling select_template().
        The assembler never imports app.ai — the caller passes this in.
    profile:
        Optional PreferenceProfile (P3).  When None or neutral, behavior is
        identical to the pre-personalization system — hard filters, scoring,
        and bundle assembly are unchanged.  When non-neutral, the profile
        drives capped re-weighting of soft scores and populates
        personalization_reasons in the trace.  Hard filters are NEVER
        bypassed by the profile.
    catalog_index:
        Optional precomputed CatalogIndex for O(1) bucket lookups (reserved
        for future use — retrieval.py will use it once upgraded).
    """
    t_start = time.perf_counter()

    # -----------------------------------------------------------------------
    # Step 1: template selection
    # Priority: runtime_template (dynamic decomposition) > static select_template
    # -----------------------------------------------------------------------
    if runtime_template is not None:
        template = runtime_template
    else:
        template = select_template(spec, templates)
    servings = spec.constraints.servings
    servings_base = template.servings_base

    # -----------------------------------------------------------------------
    # Step 2: per-slot retrieval → scoring → best selection
    # -----------------------------------------------------------------------
    selected_items: list[tuple[Slot, Product, BestResult]] = []
    all_candidates: dict[str, list[Product]] = {}   # role → ranked list (for budget swap)
    trace_selected: list[SelectedItem] = []
    trace_rejected: list[RejectedItem] = []
    constraints_satisfied: list[str] = []

    # For replacement/single_item, narrow the blank slot subcategory using
    # the subcategory the LLM extracted from the user's request. This prevents
    # semantic search from matching monitors when the user wants a charger.
    _replacement_subcat: str = ""
    if spec.goal_type in ("replacement", "single_item"):
        _replacement_subcat = (spec.attributes or {}).get("subcategory", "")

    for slot in template.slots:
        # Apply extracted subcategory override when slot is intentionally blank
        if _replacement_subcat and slot.subcategory == "":
            slot = slot.model_copy(update={"subcategory": _replacement_subcat})

        # Skip owned items
        if _slot_is_owned(slot, spec.owned_items):
            trace_rejected.append(RejectedItem(
                slot=slot.role,
                sku="(owned)",
                reason=f"skipped: '{slot.role}' already owned by user",
            ))
            continue

        # Hard filters (retrieval)
        # If a semantic_pool was provided, try it first; fall back to the full
        # catalog if the pool yields no survivors so nothing regresses.
        pool_to_use = catalog
        if semantic_pool is not None and len(semantic_pool) > 0:
            semantic_retrieval = candidates_for_slot(spec, slot, semantic_pool)
            if semantic_retrieval.candidates:
                # Semantic pool gave us survivors — use them + their rejections
                retrieval = semantic_retrieval
                pool_to_use = semantic_pool  # noqa: F841 — for clarity only
            else:
                # Semantic pool was empty after hard-filters; fall back silently
                retrieval = candidates_for_slot(spec, slot, catalog)
        else:
            # No semantic pool — keyword/catalog path (original behaviour)
            retrieval = candidates_for_slot(spec, slot, catalog)

        # Accumulate all hard-filter rejections into the trace
        for rr in retrieval.rejections:
            trace_rejected.append(RejectedItem(
                slot=rr.slot,
                sku=rr.sku,
                reason=rr.reason,
            ))

        if not retrieval.candidates:
            # Gap: required slot has no survivors
            if slot.required:
                trace_rejected.append(RejectedItem(
                    slot=slot.role,
                    sku="(no candidate)",
                    reason=f"required slot '{slot.role}' has no eligible products",
                ))
            # Optional slot with no candidates — silently skip
            continue

        # Rank survivors and pick best
        # Exclude products already selected in earlier slots (cross-slot deduplication)
        already_selected_ids = {p.id for _, p, _ in selected_items}
        unique_candidates = [p for p in retrieval.candidates if p.id not in already_selected_ids]
        if not unique_candidates:
            unique_candidates = retrieval.candidates  # fallback: allow reuse if no other options

        ranked = rank(unique_candidates, slot, spec, profile)
        all_candidates[slot.role] = ranked  # keep for budget optimiser

        result: BestResult | None = best(unique_candidates, slot, spec, profile)
        if result is None:
            continue  # should not happen after the empty-candidates guard above

        selected_items.append((slot, result.product, result))
        trace_selected.append(SelectedItem(
            slot=slot.role,
            sku=result.product.id,
            score=result.score,
            reasons=result.reasons,
            personalization_reasons=result.personalization_reasons,
        ))

    # -----------------------------------------------------------------------
    # Step 3: compatibility re-check on assembled set
    # -----------------------------------------------------------------------
    post_compat_rejections: list[RejectedItem] = []
    compatibility_target = spec.constraints.compatibility_target
    if compatibility_target is not None:
        for i, (slot, prod, br) in enumerate(selected_items):
            # Only re-check products that actually carry `provides`
            if not prod.provides:
                continue
            connector_ok = (
                compatibility_target.connector is None
                or prod.provides.get("connector") == compatibility_target.connector
            )
            wattage_ok = (
                compatibility_target.min_wattage is None
                or (prod.provides.get("wattage") or 0)
                >= compatibility_target.min_wattage
            )
            if not connector_ok or not wattage_ok:
                reason = (
                    f"post-assembly compatibility fail: "
                    f"provides={prod.provides}, "
                    f"requires connector={compatibility_target.connector}, "
                    f"min_wattage={compatibility_target.min_wattage}"
                )
                post_compat_rejections.append(
                    RejectedItem(slot=slot.role, sku=prod.id, reason=reason)
                )
                # Remove from selected
                selected_items.pop(i)
                # Remove from trace_selected
                trace_selected = [s for s in trace_selected if s.sku != prod.id]

    trace_rejected.extend(post_compat_rejections)

    # -----------------------------------------------------------------------
    # Step 4: budget optimisation (INV-07)
    # -----------------------------------------------------------------------
    budget = spec.constraints.budget_total
    budget_exceeded = False

    if budget is not None and selected_items:
        total_before = sum(item[1].price for item in selected_items)
        if total_before > budget:
            selected_items, swap_rejections = _budget_optimise(
                selected_items, all_candidates, budget, spec, profile
            )
            trace_rejected.extend(swap_rejections)

            # Rebuild trace_selected after swaps
            trace_selected = [
                SelectedItem(
                    slot=slot.role,
                    sku=prod.id,
                    score=br.score,
                    reasons=br.reasons,
                    personalization_reasons=br.personalization_reasons,
                )
                for slot, prod, br in selected_items
            ]

            total_after = sum(item[1].price for item in selected_items)
            if total_after > budget:
                budget_exceeded = True
                trace_rejected.append(RejectedItem(
                    slot="(budget)",
                    sku="(bundle)",
                    reason=(
                        f"bundle total ${total_after:.2f} exceeds budget "
                        f"${budget:.2f} after exhausting all swaps"
                    ),
                ))

    # -----------------------------------------------------------------------
    # Step 5: constraints_satisfied accounting
    # -----------------------------------------------------------------------
    if spec.constraints.dietary:
        constraints_satisfied.append(f"dietary={spec.constraints.dietary}")
    if budget is not None and not budget_exceeded:
        constraints_satisfied.append("budget")
    if servings is not None:
        constraints_satisfied.append(f"servings={servings}")
    if compatibility_target is not None and not post_compat_rejections:
        constraints_satisfied.append("compatibility")

    # -----------------------------------------------------------------------
    # Step 6: build DecisionTrace + Bundle (ALWAYS — no None trace path)
    # -----------------------------------------------------------------------
    t_end = time.perf_counter()
    elapsed_ms = (t_end - t_start) * 1000.0

    bundle_items = [prod for _, prod, _ in selected_items]
    total_price = round(sum(p.price for p in bundle_items), 2)
    max_eta = max((p.delivery_eta_min for p in bundle_items), default=0)

    trace = DecisionTrace(
        intent_id=spec.intent_id,
        selected=trace_selected,
        rejected=trace_rejected,
        totals=BundleTotals(
            price=total_price,
            budget=budget,
            delivery_eta_min=max_eta,
            budget_exceeded=budget_exceeded,
        ),
        constraints_satisfied=constraints_satisfied,
        time_ms=round(elapsed_ms, 2),
    )

    return Bundle(
        bundle_id=str(uuid.uuid4()),
        intent_id=spec.intent_id,
        items=bundle_items,
        total_price=total_price,
        trace=trace,
        explanation=None,  # filled later by app.ai.Explainer (INV-04)
    )
