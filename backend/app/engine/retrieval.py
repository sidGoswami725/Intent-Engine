"""app.engine.retrieval — pure hard-filter retrieval for a single bundle slot.

Responsibility : given an IntentSpec, a Slot, and the full in-memory catalog,
                 return only the Product rows that survive every hard filter.
                 No scoring, no ranking, no randomness.

MUST NOT       : import app.ai, anthropic, openai, google.generativeai, httpx,
                 requests, aiohttp, or any HTTP / model-client library (INV-01).
                 Results are fully deterministic: same inputs → identical output (INV-06).

Hard-filter order (per master-plan Section 4):
  1. category match       — product.category == slot resolved category (from spec)
  2. subcategory match    — product.subcategory == effective subcategory (after dietary sub)
  3. dietary flags        — product.dietary_flags ⊇ spec.constraints.dietary
  4. compatibility        — if compatibility_target set (explicit or resolved from device):
                              provides.connector == target.connector
                              AND provides.wattage >= target.min_wattage
  5. availability         — product.availability == "in_stock"

Compatibility resolution order (additive, backward-compatible):
  a. If spec.constraints.compatibility_target is already set → use it directly.
  b. Else if spec.attributes["device"] is set → look it up in compat_rules
     via resolve_compatibility_target() and apply the result.
  c. Else → no compatibility filter (unchanged behaviour).

Every eliminated product is captured in a RejectionRecord so callers can build
the DecisionTrace.rejected list (INV-06).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.contracts import IntentSpec, Product
from app.contracts.models import CompatibilityTarget, Slot


# ---------------------------------------------------------------------------
# Public result type
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RejectionRecord:
    """Lightweight record of one product eliminated by a hard filter."""

    sku: str
    slot: str
    reason: str


@dataclass
class RetrievalResult:
    """Survivors + rejection log returned by candidates_for_slot."""

    candidates: list[Product] = field(default_factory=list)
    rejections: list[RejectionRecord] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Compatibility target resolution from structured data
# ---------------------------------------------------------------------------


def resolve_compatibility_target(
    device_string: str,
    rules: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    """Look up a device string in the compat_rules map.

    Matching strategy (in order):
      1. Exact case-insensitive match.
      2. Rule key is a substring of the device string (e.g. device="MacBook Pro 14 2023"
         matches key "macbook pro 14").
      3. Device string is a substring of the rule key (e.g. device="MacBook 14"
         matched against key "macbook pro 14" — checked with all key words present
         in device).

    Parameters
    ----------
    device_string:
        The device name as extracted by the LLM (e.g. "MacBook Pro 14 2023").
    rules:
        The compat_rules dict loaded by app.catalog.compat_rules.load_compat_rules().

    Returns
    -------
    dict | None
        The matching rule dict (with keys connector, min_wattage) or None if
        no rule matches.
    """
    if not device_string:
        return None
    device_lower = device_string.lower()

    # Pass 1: rule key is a substring of the device string (most specific match first)
    # Sort by key length descending so longer (more specific) patterns win
    for pattern, rule in sorted(rules.items(), key=lambda x: len(x[0]), reverse=True):
        if pattern in device_lower:
            return rule

    # Pass 2: all significant tokens from the rule key appear in the device string
    # (handles "MacBook 14" matching "macbook pro 14" by sharing "macbook" and "14")
    device_tokens = set(device_lower.split())
    for pattern, rule in sorted(rules.items(), key=lambda x: len(x[0]), reverse=True):
        pattern_tokens = set(pattern.split())
        # Require at least 2 matching tokens to avoid false positives on single words
        shared = pattern_tokens & device_tokens
        if len(shared) >= 2 and len(shared) >= len(pattern_tokens) - 1:
            return rule

    return None


def _get_effective_compat_target(
    spec: IntentSpec,
) -> CompatibilityTarget | None:
    """Return the effective CompatibilityTarget for *spec*.

    Resolution order:
      1. spec.constraints.compatibility_target already set → use it.
      2. spec.attributes["device"] set → look up in compat_rules.
      3. Neither → return None (no compat filter).

    This function loads compat_rules lazily so it is only read when actually
    needed (charger / electronics replacement scenarios).
    """
    # Priority 1: explicit target already set (backward-compat, test fixtures)
    if spec.constraints.compatibility_target is not None:
        return spec.constraints.compatibility_target

    # Priority 2: device string in attributes → data-driven lookup
    device: str = spec.attributes.get("device", "") or ""
    if not device:
        return None

    # Import the catalog compat-rules loader — this is app.catalog, not app.ai.
    # The engine is allowed to import app.catalog (it's not app.ai or an SDK).
    from app.catalog.compat_rules import load_compat_rules  # noqa: PLC0415
    rules = load_compat_rules()
    matched = resolve_compatibility_target(device, rules)
    if matched is None:
        return None

    return CompatibilityTarget(
        connector=matched.get("connector"),
        min_wattage=matched.get("min_wattage"),
    )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _effective_subcategory(slot: Slot, dietary: list[str]) -> str:
    """Return the subcategory to match after applying dietary substitutions.

    If the spec's dietary constraints trigger a substitution defined on the
    slot, return the substituted subcategory; otherwise return slot.subcategory.

    Example: slot.subcategory="cheese", dietary=["vegan"],
             slot.dietary_substitutions={"vegan":"vegan_cheese"}
             → returns "vegan_cheese"
    """
    for diet_flag in dietary:
        if diet_flag in slot.dietary_substitutions:
            return slot.dietary_substitutions[diet_flag]
    return slot.subcategory


def _satisfies_dietary(product: Product, required_dietary: list[str]) -> bool:
    """Return True iff product.dietary_flags is a superset of required_dietary."""
    if not required_dietary:
        return True
    product_flags = set(product.dietary_flags)
    return all(flag in product_flags for flag in required_dietary)


def _satisfies_compatibility(
    product: Product,
    compat_target: CompatibilityTarget | None,
) -> tuple[bool, str]:
    """Return (passes, reason_if_fails) for the compatibility hard filter.

    Only evaluated when compat_target is not None.
    Checks:
      - provides.connector == target.connector  (if target.connector is set)
      - provides.wattage >= target.min_wattage  (if target.min_wattage is set)
    """
    if compat_target is None:
        return True, ""

    # connector check
    if compat_target.connector is not None:
        product_connector = product.provides.get("connector")
        if product_connector != compat_target.connector:
            return False, (
                f"connector mismatch: provides '{product_connector}', "
                f"requires '{compat_target.connector}'"
            )

    # wattage check
    if compat_target.min_wattage is not None:
        product_wattage = product.provides.get("wattage")
        if product_wattage is None:
            return False, "no wattage in provides"
        if product_wattage < compat_target.min_wattage:
            return False, (
                f"below required wattage "
                f"({product_wattage}W < {compat_target.min_wattage}W)"
            )

    return True, ""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def candidates_for_slot(
    spec: IntentSpec,
    slot: Slot,
    catalog: list[Product],
) -> RetrievalResult:
    """Apply all hard filters to *catalog* for the given *slot* and *spec*.

    Returns a RetrievalResult containing:
      - candidates : products that passed every hard filter
      - rejections : one RejectionRecord per eliminated product with its reason

    Filters are applied in order; the first failing filter short-circuits the
    remaining checks for that product (avoids confusing multi-reason records).

    This function is pure and deterministic: given the same arguments it always
    returns the same result (INV-06).  It never modifies its inputs.
    """
    dietary: list[str] = spec.constraints.dietary
    effective_subcat = _effective_subcategory(slot, dietary)

    # Use per-slot category override when provided (runtime/decomposed templates),
    # otherwise fall back to spec.category (all static templates — unchanged).
    effective_category = slot.category if slot.category else spec.category

    # Resolve effective compatibility target once for all products in this slot.
    compat_target = _get_effective_compat_target(spec)

    candidates: list[Product] = []
    rejections: list[RejectionRecord] = []

    for product in catalog:
        slot_role = slot.role

        # ------------------------------------------------------------------
        # Filter 1: category match
        # ------------------------------------------------------------------
        if product.category != effective_category:
            rejections.append(RejectionRecord(
                sku=product.id, slot=slot_role,
                reason=f"category mismatch: '{product.category}' != '{effective_category}'",
            ))
            continue

        # ------------------------------------------------------------------
        # Filter 2: subcategory match (after dietary substitution)
        # An empty effective_subcat ("") means "any subcategory within the
        # category" — used by the single_item template which intentionally
        # leaves subcategory blank so compatibility drives selection.
        # ------------------------------------------------------------------
        if effective_subcat != "" and product.subcategory != effective_subcat:
            rejections.append(RejectionRecord(
                sku=product.id, slot=slot_role,
                reason=(
                    f"subcategory mismatch: '{product.subcategory}' "
                    f"!= '{effective_subcat}'"
                ),
            ))
            continue

        # ------------------------------------------------------------------
        # Filter 3: dietary flags
        # ------------------------------------------------------------------
        if not _satisfies_dietary(product, dietary):
            rejections.append(RejectionRecord(
                sku=product.id, slot=slot_role,
                reason=(
                    f"dietary flags {product.dietary_flags!r} do not satisfy "
                    f"required {dietary!r}"
                ),
            ))
            continue

        # ------------------------------------------------------------------
        # Filter 4: compatibility (explicit target OR device-rule lookup)
        # ------------------------------------------------------------------
        passes_compat, compat_reason = _satisfies_compatibility(product, compat_target)
        if not passes_compat:
            rejections.append(RejectionRecord(
                sku=product.id, slot=slot_role,
                reason=compat_reason,
            ))
            continue

        # ------------------------------------------------------------------
        # Filter 5: availability
        # ------------------------------------------------------------------
        if product.availability != "in_stock":
            rejections.append(RejectionRecord(
                sku=product.id, slot=slot_role,
                reason=f"not in stock: availability='{product.availability}'",
            ))
            continue

        # Passed all filters
        candidates.append(product)

    return RetrievalResult(candidates=candidates, rejections=rejections)
