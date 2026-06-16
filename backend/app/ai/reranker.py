"""app.ai.reranker — LLM-based product selection from a candidate pool.

Responsibility: given a user query and a pre-filtered candidate list (already
                narrowed by category + semantic similarity), ask the LLM to
                pick the single best matching product AND rate how well it
                actually matches (relevance_score 0.0–1.0).

Used for replacement / single_item intents where hard-filter + cosine scoring
is too coarse (wrong subcategory extraction, poor catalog coverage, etc.) and
for per-slot selection on dynamic (calendar / magic-link) kits.

Returns the selected Product, or None so the caller can fall back to the
deterministic assembler path.  A pick whose relevance_score falls below
*min_relevance* is treated as "no confident match" (None) so the caller does
not ship a forced, low-quality product.
"""

from __future__ import annotations

from app.ai.gateway import LLMGateway
from app.ai.prompts import RERANKER_SCHEMA, RERANKER_SYSTEM
from app.contracts import Product

# Max candidates to send to the LLM — keeps token usage predictable.
_TOP_N = 25
# Description snippet length sent per product.
_DESC_CHARS = 150
# Default minimum relevance below which a pick is rejected (treated as None).
_MIN_RELEVANCE = 0.6


def rerank(
    query: str,
    candidates: list[Product],
    gateway: LLMGateway,
    min_relevance: float = _MIN_RELEVANCE,
) -> Product | None:
    """Select the best product from *candidates* for the user's *query*.

    Parameters
    ----------
    query:
        The original user query (raw_input from IntentSpec, or a slot's
        semantic_need for per-slot kit selection).
    candidates:
        Pre-filtered candidate products (already narrowed by category and
        semantic similarity). Only the first _TOP_N are sent to the LLM.
    gateway:
        LLMGateway for the LLM call.
    min_relevance:
        Minimum relevance_score the LLM must assign for the pick to be
        accepted. Picks scored below this are rejected (returns None) so the
        caller can drop the slot / fall back rather than ship a weak match.

    Returns
    -------
    Product | None
        The selected product, or None if the LLM returned null / an invalid
        ID / a below-threshold relevance_score / raised an exception (all
        treated as "no confident match").
    """
    if not candidates:
        return None

    pool = candidates[:_TOP_N]
    id_to_product: dict[str, Product] = {p.id: p for p in pool}

    lines: list[str] = []
    for i, p in enumerate(pool, 1):
        desc = (p.description or "")[:_DESC_CHARS].replace("\n", " ")
        lines.append(
            f"{i}. ID={p.id} | {p.title} | ${p.price:.2f} "
            f"| {p.category}/{p.subcategory} | {desc}"
        )

    user_message = (
        f"User query: {query}\n\n"
        f"Candidate products:\n" + "\n".join(lines)
    )

    try:
        result = gateway.complete_json(
            system=RERANKER_SYSTEM,
            user=user_message,
            schema=RERANKER_SCHEMA,
        )
        picked_id = result.get("selected_product_id")
        if not picked_id or picked_id not in id_to_product:
            return None

        # Parse the relevance score defensively.  If the model returned a valid
        # ID but no parseable score, treat it as a pass (1.0) so we never
        # regress below the pre-score behaviour; only an explicit low score
        # rejects the pick.
        try:
            score = float(result.get("relevance_score", 1.0))
        except (TypeError, ValueError):
            score = 1.0

        if score < min_relevance:
            return None

        return id_to_product[picked_id]
    except Exception:  # noqa: BLE001
        pass

    return None
