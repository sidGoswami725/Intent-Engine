"""app.ai.explainer — turn a DecisionTrace into a natural-language explanation.

Responsibility : serialise a DecisionTrace to a compact text representation,
                 call LLMGateway.complete_text, and return the result string.

MUST NOT       : accept, import, or reference the catalog, IntentSpec, raw_input,
                 app.engine, or app.catalog (INV-04).
                 The model receives ONLY trace-derived content — it cannot invent
                 products, prices, or reasons not present in the trace (INV-02).
                 This is exactly one LLM call: the second and final call on the
                 critical path (INV-10).

Token-budget management
-----------------------
For large catalogs a full DecisionTrace may contain thousands of rejected
records (mostly "category mismatch" lines that are meaningless for explanation).
_summarise_trace_for_explanation() produces a trimmed representation that:
  - Keeps ALL selected items (required for a correct explanation).
  - Keeps ONLY *notable* rejections — those with reasons other than
    category/subcategory mismatch — capped at MAX_NOTABLE_REJECTIONS_PER_SLOT
    per slot.  This eliminates >95% of the noise while preserving the
    semantically important rejections (wattage failures, OOS, dietary).
  - The full DecisionTrace object is NEVER modified; trimming is view-only.
"""

from __future__ import annotations

import re
from collections import defaultdict

from app.ai.gateway import LLMGateway
from app.ai.prompts import EXPLAINER_SYSTEM
from app.contracts.models import DecisionTrace, RejectedItem

# Maximum notable rejections to include PER SLOT in the explanation payload.
# "Notable" = reason is NOT a category/subcategory mismatch.
MAX_NOTABLE_REJECTIONS_PER_SLOT: int = 3

# Patterns for rejections that add zero value to an explanation
_NOISE_PATTERNS = re.compile(
    r"^(category mismatch|subcategory mismatch|skipped:.*owned)",
    re.IGNORECASE,
)


def _is_notable_rejection(item: RejectedItem) -> bool:
    """Return True if this rejection is worth mentioning in an explanation."""
    return not _NOISE_PATTERNS.match(item.reason)


def _summarise_trace_for_explanation(trace: DecisionTrace) -> str:
    """Build a token-efficient user message from *trace*.

    Keeps all selected items and only meaningful rejected items.
    Does NOT modify the trace object.
    """
    # --- Selected (always include all) ---
    selected_lines: list[str] = []
    for item in trace.selected:
        reasons_str = ", ".join(item.reasons) if item.reasons else "top score"
        selected_lines.append(
            f"  - slot={item.slot!r}, sku={item.sku!r}, "
            f"score={item.score:.3f}, reasons=[{reasons_str}]"
        )

    # --- Rejected: only notable, capped per slot ---
    per_slot: dict[str, list[str]] = defaultdict(list)
    for item in trace.rejected:
        if not _is_notable_rejection(item):
            continue
        bucket = per_slot[item.slot]
        if len(bucket) < MAX_NOTABLE_REJECTIONS_PER_SLOT:
            bucket.append(
                f"  - slot={item.slot!r}, sku={item.sku!r}, reason={item.reason!r}"
            )

    notable_rejected_lines: list[str] = []
    for lines in per_slot.values():
        notable_rejected_lines.extend(lines)

    satisfied = ", ".join(trace.constraints_satisfied) or "none recorded"

    parts: list[str] = [
        "DecisionTrace (summary):",
        "",
        "Selected products:",
    ]
    parts.extend(selected_lines if selected_lines else ["  (none)"])

    parts += ["", "Notable rejections (compatibility/availability/dietary only):"]
    parts.extend(notable_rejected_lines if notable_rejected_lines else ["  (none)"])

    parts += [
        "",
        "Totals:",
        f"  price: {trace.totals.price}",
        f"  budget: {trace.totals.budget}",
        f"  budget_exceeded: {trace.totals.budget_exceeded}",
        f"  delivery_eta_min: {trace.totals.delivery_eta_min}",
        "",
        f"Constraints satisfied: {satisfied}",
    ]
    return "\n".join(parts)


# Keep the original full serialiser available for debugging / tests that assert
# on specific fields.
def _trace_to_user_message(trace: DecisionTrace) -> str:
    """Full trace serialisation (kept for backward-compat and debugging).

    Use _summarise_trace_for_explanation() for the production explain() path
    to stay within model token limits.
    """
    selected_lines = []
    for item in trace.selected:
        reasons_str = ", ".join(item.reasons) if item.reasons else "top score"
        selected_lines.append(
            f"  - slot={item.slot!r}, sku={item.sku!r}, "
            f"score={item.score:.3f}, reasons=[{reasons_str}]"
        )

    rejected_lines = []
    for item in trace.rejected:
        rejected_lines.append(
            f"  - slot={item.slot!r}, sku={item.sku!r}, reason={item.reason!r}"
        )

    satisfied = ", ".join(trace.constraints_satisfied) or "none recorded"

    parts: list[str] = [
        "DecisionTrace:",
        f"  intent_id: {trace.intent_id}",
        f"  time_ms: {trace.time_ms:.1f}",
        "",
        "Selected products:",
    ]
    parts.extend(selected_lines if selected_lines else ["  (none)"])
    parts += [
        "",
        "Rejected products (with reasons):",
    ]
    parts.extend(rejected_lines if rejected_lines else ["  (none)"])
    parts += [
        "",
        "Totals:",
        f"  price: {trace.totals.price}",
        f"  budget: {trace.totals.budget}",
        f"  delivery_eta_min: {trace.totals.delivery_eta_min}",
        f"  budget_exceeded: {trace.totals.budget_exceeded}",
        "",
        f"Constraints satisfied: {satisfied}",
    ]
    return "\n".join(parts)


def explain(trace: DecisionTrace, gateway: LLMGateway) -> str:
    """Generate a concise natural-language explanation from *trace*.

    Parameters
    ----------
    trace:
        The DecisionTrace produced by the engine.  This is the ONLY data source
        for the explanation (INV-04).
    gateway:
        Any LLMGateway implementation.  Use FakeGateway in tests.

    Returns
    -------
    str
        A short, friendly explanation (2-4 sentences) of what was selected,
        why, and why notable alternatives were excluded.
    """
    # Use the summarised view to stay within model token limits while
    # preserving all semantically useful information for the explanation.
    user_message = _summarise_trace_for_explanation(trace)
    return gateway.complete_text(system=EXPLAINER_SYSTEM, user=user_message)
