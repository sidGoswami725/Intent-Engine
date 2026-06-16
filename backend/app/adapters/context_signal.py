"""app.adapters.context_signal — build an IntentSpec from a pre-extracted
context engine signal (magic link or calendar intent).

Responsibility : convert the structured output of the context engine
                 (intent label, entities list, event_type, people_count)
                 into an IntentSpec that triggers the decomposer rather than
                 falling back to a static template.

Why this exists
---------------
The context engine has already done the hard extraction work — it scraped
the page, pulled the transcript, and identified intent + specific entities.
Sending that back through the typed LLM extractor a second time loses
almost all of that richness:
  1. The LLM extraction prompt maps free-form text to one of ~5 goal_types.
  2. goal_type="recipe" or "kit" with a matching static template_id bypasses
     the decomposer entirely — the engine assembles a fixed set of slots that
     has nothing to do with the specific items the context engine found.
  3. The entity list ("unsalted butter", "all-purpose flour", "baking soda")
     never reaches the engine at all.

This adapter builds the IntentSpec directly from the structured fields,
sets goal_type="kit" with NO template_id so the decomposer MUST run,
and embeds the entity list into raw_input so the decomposer prompt has
the full context it needs to build accurate slots.

MUST NOT : import app.engine, app.catalog, or any LLM provider (INV-01).
           This is purely structural mapping — no LLM calls here.
"""

from __future__ import annotations

from app.contracts import IntentSpec
from app.contracts.models import ContextSignalRequest, Constraints

# ---------------------------------------------------------------------------
# Intent label → category mapping
# ---------------------------------------------------------------------------

_INTENT_TO_CATEGORY: dict[str, str] = {
    "recipe":        "grocery",
    "groceries":     "grocery",
    "party":         "grocery",
    "birthday":      "grocery",
    "dinner":        "grocery",
    "fitness":       "outdoor_sports",
    "travel":        "travel_bags",
    "electronics":   "electronics",
    "diy":           "tools_hardware",
    "home_repair":   "tools_hardware",
    "gardening":     "outdoor_sports",
    "beauty":        "personal_care",
    "gifting":       "crafts_hobbies",
    "home_decor":    "home_living",
    "entertainment": "grocery",   # snacks/drinks for entertainment
    "outdoor":       "outdoor_sports",
    "kitchen":       "kitchen",
    "study":         "office",
    "gaming":        "gaming",
    "office":        "office",
}

_DEFAULT_CATEGORY = "grocery"

# ---------------------------------------------------------------------------
# Intent label → static template_id mapping
# When a well-known template exists for the intent, use it.
# This lets select_template() succeed and avoids sending a weakly-formed
# raw_input to the decomposer, which was causing slot subcategory mismatches
# and 0-item bundles on calendar / magic-link paths.
# Leave the mapping absent (None) for intents where the decomposer is
# genuinely needed (e.g. fine-grained party/birthday sub-events).
# ---------------------------------------------------------------------------

_INTENT_TO_TEMPLATE_ID: dict[str, str | None] = {
    "fitness":       "kit_running",
    "travel":        "kit_travel",
    "recipe":        None,   # recipe uses goal_type="recipe", not kit
    "groceries":     None,
    "party":         None,
    "birthday":      None,
    "dinner":        None,
    "entertainment": None,
}


def _category_from_intent(intent: str) -> str:
    return _INTENT_TO_CATEGORY.get(intent.lower().strip(), _DEFAULT_CATEGORY)


def _template_id_from_intent(intent: str) -> str | None:
    """Return a static template_id for well-known intents, None otherwise."""
    return _INTENT_TO_TEMPLATE_ID.get(intent.lower().strip())


def _build_raw_input(request: ContextSignalRequest) -> str:
    """Build a rich, decomposer-ready raw_input from the structured signal.

    The decomposer uses raw_input as its primary context, so this string
    needs to carry: what kind of thing is needed, for what occasion, how
    many people, and the specific items the context engine found.
    """
    parts: list[str] = []

    intent = request.intent.strip().lower() if request.intent else ""
    event_type = (request.event_type or "").strip().lower().replace("_", " ")

    # Lead with the most descriptive phrase
    if event_type and event_type != "unknown":
        if intent and intent != "unknown" and intent != event_type:
            parts.append(f"{intent} for {event_type}")
        else:
            parts.append(event_type)
    elif intent and intent != "unknown":
        parts.append(intent)

    if request.people_count:
        parts.append(f"for {request.people_count} people")

    # The entities are the most specific signal — list them all
    if request.entities:
        parts.append("including " + ", ".join(request.entities))

    if request.source_url:
        parts.append(f"(from {request.source_url})")

    return " ".join(parts) if parts else "shopping"


def to_intent(request: ContextSignalRequest) -> IntentSpec:
    """Convert a ContextSignalRequest into an IntentSpec.

    Key design decisions:
    - goal_type is "recipe" for recipe intents (uses the static recipe template
      which has proper subcategory-aligned slots), and "kit" for everything else.
    - For kit intents with a known static template_id (e.g. fitness → kit_running,
      travel → kit_travel), we set template_id so select_template() succeeds
      immediately — no decomposer call on a weakly-formed raw_input.
    - For kit intents without a static template match, template_id is omitted so
      the decomposer runs. In that case _build_raw_input embeds the entity list
      so the decomposer has the full context to build accurate slots.
    - Entities are always stored in spec.attributes["entities"] so that
      _run_pipeline's per-entity semantic pooling can use them regardless of
      which template path was taken.
    - people_count flows into constraints.servings.
    - source is "typed" (not "ambient") so no signal_mocked flag is set.
    """
    intent_lower = (request.intent or "unknown").lower().strip()
    category = _category_from_intent(intent_lower)
    raw_input = _build_raw_input(request)

    # Determine goal_type and template_id
    # For recipe intents, keep goal_type="kit" (no template_id) so the decomposer
    # runs with the actual entity list extracted by the context engine.
    # Using goal_type="recipe" would select a static pasta template whose slots
    # have nothing to do with the specific ingredients the context engine found.
    # The per-entity semantic pool (step 2 of _run_pipeline) will then find the
    # right products across the full catalog.
    goal_type = "kit"
    template_id = _template_id_from_intent(intent_lower) if intent_lower != "recipe" else None

    attributes: dict = {
        "intent_label": request.intent,
        "event_type": request.event_type,
        "entities": request.entities,
    }
    # Only inject template_id when we have a known static match.
    # Absent template_id forces the decomposer for unknown intents.
    if template_id is not None:
        attributes["template_id"] = template_id

    return IntentSpec(
        source="typed",
        raw_input=raw_input,
        goal_type=goal_type,
        category=category,
        attributes=attributes,
        constraints=Constraints(
            servings=request.people_count,
            budget_total=request.budget_total,
        ),
        owned_items=[],
        urgency="medium",
    )
