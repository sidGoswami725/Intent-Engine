"""app.ai.decomposer — dynamic intent decomposition into need-slots.

Responsibility : call the LLM once to convert a free-form IntentSpec into a
                 RuntimeTemplate (a list of typed need-slots) when no static
                 BundleTemplate matches.  The LLM returns ONLY structural
                 slot descriptions — never product names, SKUs, or prices.

MUST NOT       : reference catalog data, product ids, scoring logic, or
                 import app.engine / app.catalog (INV-01, INV-02).
                 The deterministic engine remains responsible for all product
                 selection after decomposition.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.ai.gateway import LLMGateway
from app.ai.prompts import DECOMPOSER_SCHEMA, DECOMPOSER_SYSTEM
from app.contracts.models import BundleTemplate, Slot


# ---------------------------------------------------------------------------
# RuntimeTemplate — a BundleTemplate built at request time from LLM output
# ---------------------------------------------------------------------------

class NeedSlot(BaseModel):
    """One need-slot returned by the decomposer.

    Contains ONLY structural information (role + subcategory + required flag).
    No product names, SKUs, prices, or brand names allowed here.
    """

    role: str = Field(
        description="Short identifier for this slot (e.g. 'shoes', 'water_bottle')."
    )
    subcategory: str = Field(
        description="Catalog subcategory to search (e.g. 'running_shoes', 'water_bottle')."
    )
    semantic_need: str = Field(
        description=(
            "Natural-language description of what is needed for this slot "
            "(e.g. 'lightweight running shoes for road running'). "
            "Used for semantic retrieval. MUST NOT contain product names or brands."
        )
    )
    required: bool = Field(
        default=True,
        description="Whether this slot must be filled for the bundle to be valid.",
    )
    category: str = Field(
        default="",
        description="Product category for this slot (e.g. 'fitness', 'electronics').",
    )


class DecomposedNeeds(BaseModel):
    """Schema-constrained output from the decomposer LLM call."""

    needs: list[NeedSlot] = Field(
        description="List of need-slots decomposed from the user's intent."
    )


class DecompositionError(ValueError):
    """Raised when decomposition fails validation or the LLM call fails."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_PRODUCT_NAME_PATTERNS = re.compile(
    r"\b(nike|adidas|apple|samsung|sony|logitech|anker|barilla|amazon|"
    r"sku_|asin_|B0[A-Z0-9]{8})\b",
    re.IGNORECASE,
)


def _contains_product_reference(text: str) -> bool:
    """Return True if text appears to contain a brand name or SKU."""
    return bool(_PRODUCT_NAME_PATTERNS.search(text))


def _to_runtime_template(
    decomposed: DecomposedNeeds,
    spec_goal_type: str,
) -> BundleTemplate:
    """Convert the LLM's DecomposedNeeds into a BundleTemplate-compatible object.

    The returned BundleTemplate has:
      - template_id = "dynamic_{intent_id[:8]}"
      - type = "kit"  (dynamic bundles are always kit-style)
      - slots from the decomposed needs

    It is structurally identical to a static BundleTemplate so assemble()
    needs no modification to process it.
    """
    slots = [
        Slot(
            role=n.role,
            subcategory=n.subcategory,
            required=n.required,
            category=n.category,    # per-slot category for multi-category bundles
            semantic_need=n.semantic_need,  # used as the per-slot retrieval query
            dietary_substitutions={},
        )
        for n in decomposed.needs
    ]
    return BundleTemplate(
        template_id="dynamic",
        type="kit",
        servings_base=None,
        slots=slots,
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def decompose(
    spec_raw_input: str,
    spec_category: str,
    spec_goal_type: str,
    gateway: LLMGateway,
) -> BundleTemplate:
    """Decompose a free-form need into a RuntimeTemplate via the LLM.

    Parameters
    ----------
    spec_raw_input:
        The user's original need string (e.g. "I want to start gardening").
    spec_category:
        The category from the IntentSpec (used as context hint to the model).
    spec_goal_type:
        The goal_type from the IntentSpec (e.g. "kit").
    gateway:
        Any LLMGateway implementation.  Use FakeGateway in tests.

    Returns
    -------
    BundleTemplate
        A RuntimeTemplate with type="kit" and slots derived from the LLM output.
        Structurally identical to a static BundleTemplate.

    Raises
    ------
    DecompositionError
        If the LLM call fails, returns invalid JSON, fails Pydantic validation,
        or returns output containing product names/SKUs.
    """
    user_message = (
        f'User need: "{spec_raw_input}"\n'
        f"Category hint: {spec_category}\n"
        f"Goal type: {spec_goal_type}"
    )

    try:
        raw: dict[str, Any] = gateway.complete_json(
            system=DECOMPOSER_SYSTEM,
            user=user_message,
            schema=DECOMPOSER_SCHEMA,
        )
    except Exception as exc:
        raise DecompositionError(
            f"LLM call failed during decomposition: {exc}"
        ) from exc

    # Validate the returned dict
    try:
        decomposed = DecomposedNeeds.model_validate(raw)
    except ValidationError as exc:
        raise DecompositionError(
            f"Decomposition output failed schema validation.\n"
            f"Dict received: {raw}\nErrors: {exc}"
        ) from exc

    if not decomposed.needs:
        raise DecompositionError(
            "Decomposition returned an empty needs list."
        )

    # Guard: LLM must not name products or brands in slot descriptions
    for slot in decomposed.needs:
        for field_val in (slot.role, slot.subcategory, slot.semantic_need):
            if _contains_product_reference(field_val):
                raise DecompositionError(
                    f"Decomposition slot '{slot.role}' contains a product name or brand "
                    f"reference in field '{field_val}'. The decomposer must return "
                    f"structural needs only."
                )

    return _to_runtime_template(decomposed, spec_goal_type)
