"""app.contracts.models — all Pydantic v2 typed models for the Intent-to-Commerce Engine.

Responsibility : define the shared data contract used by every layer.
MUST NOT       : contain business logic, I/O, LLM calls, or imports from app.engine / app.ai.
"""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Sub-models
# ---------------------------------------------------------------------------


class CompatibilityTarget(BaseModel):
    """Describes the hardware compatibility requirements for a replacement item."""

    connector: str | None = None
    min_wattage: int | None = None
    # Open extension point — any extra k/v pairs (e.g. "socket_type", "voltage")
    model_config = {"extra": "allow"}


class Constraints(BaseModel):
    """Strict typed sub-model for all intent constraints.

    Using a typed model (not a free dict) so that every constraint is
    validated on ingestion and the engine can rely on known field names.
    """

    budget_total: float | None = None
    currency: str = "USD"
    dietary: list[str] = Field(default_factory=list)
    servings: int | None = None
    deadline: str | None = None          # e.g. "tonight", "tomorrow", ISO-8601 string
    compatibility_target: CompatibilityTarget | None = None


# ---------------------------------------------------------------------------
# Identity / personalization contracts (P1)
# Placed here so app/engine can reference them later WITHOUT importing app/identity.
# ---------------------------------------------------------------------------


class OrderItem(BaseModel):
    """One line-item in a past order — carries the signals used for profile derivation."""

    product_id: str
    title: str
    brand: str | None = None          # e.g. "Apple", "Logitech", "Generic"
    category: str
    subcategory: str
    price: float
    rating: float


class Order(BaseModel):
    """A single purchase event for a user."""

    order_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    timestamp: str                    # ISO-8601 string; sortable
    items: list[OrderItem] = Field(default_factory=list)


class User(BaseModel):
    """A registered user (or demo persona).  No PII beyond email + display name."""

    user_id: str
    email: str
    display_name: str
    explicit_prefs: dict[str, Any] | None = None   # optional future extension


# ---------------------------------------------------------------------------
# Core domain models
# ---------------------------------------------------------------------------


class IntentSpec(BaseModel):
    """Canonical intermediate representation produced by every adapter.

    This is the ONLY input the engine accepts (INV-03).
    """

    intent_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    source: Literal["typed", "page", "ambient"]
    raw_input: str = ""
    goal_type: Literal["recipe", "replacement", "kit", "single_item"]
    category: str
    attributes: dict[str, Any] = Field(default_factory=dict)
    constraints: Constraints = Field(default_factory=Constraints)
    owned_items: list[str] = Field(default_factory=list)
    urgency: Literal["low", "medium", "high"] | None = None
    # Ambient-only flag — must be True when source == "ambient" (INV-09)
    signal_mocked: bool = False


class Product(BaseModel):
    """A single item in the in-memory catalog."""

    id: str
    title: str
    category: str
    subcategory: str
    price: float
    rating: float = Field(ge=0.0, le=5.0)
    review_count: int = Field(ge=0)
    availability: Literal["in_stock", "out_of_stock", "limited"]
    delivery_eta_min: int = Field(ge=0)          # minutes
    attributes: dict[str, Any] = Field(default_factory=dict)
    dietary_flags: list[str] = Field(default_factory=list)
    provides: dict[str, Any] = Field(default_factory=dict)   # e.g. connector, wattage
    requires: dict[str, Any] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list)
    sponsored: bool = False
    image_url: str | None = None
    # -----------------------------------------------------------------------
    # New optional fields (Stage 11 / catalog expansion)
    # All have defaults so every existing catalog row still validates.
    # -----------------------------------------------------------------------
    description: str = ""
    """Short free-text description — rich embedding fuel for semantic retrieval."""
    compatibility_metadata: dict[str, Any] = Field(default_factory=dict)
    """Structured provides/requires mirror kept for semantic search convenience.
    The engine still uses provides/requires directly; this is additive metadata."""
    image_url_placeholder: str = ""
    """Deterministic placeholder URL (no live image fetch required)."""


class Slot(BaseModel):
    """One slot inside a BundleTemplate — maps to a subcategory + quantity."""

    role: str
    subcategory: str
    qty_per_serving: float | None = None
    unit: str | None = None
    required: bool = True
    dietary_substitutions: dict[str, str] = Field(default_factory=dict)
    category: str = ""
    """Optional per-slot category override.  Used by runtime templates from the
    decomposer so that multi-category bundles (e.g. office + electronics slots
    in one kit) can each query their own category.  Empty string means
    'use spec.category' (unchanged behaviour for all static templates)."""
    semantic_need: str = ""
    """Optional natural-language description of what this slot needs, produced by
    the decomposer specifically for semantic retrieval (e.g. 'birthday candles to
    put on a cake').  Far more discriminating than role + raw_input because it is
    unique per slot.  Empty string for static templates, where role/subcategory
    already drive retrieval."""


class BundleTemplate(BaseModel):
    """Describes how to assemble a complete bundle for a given goal type."""

    template_id: str
    type: Literal["recipe", "kit", "single_item"]
    servings_base: int | None = None
    slots: list[Slot] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Decision trace models
# ---------------------------------------------------------------------------


class SelectedItem(BaseModel):
    """One product chosen by the engine for a specific slot."""

    slot: str
    sku: str
    score: float = Field(ge=0.0, le=1.0)
    reasons: list[str] = Field(default_factory=list)
    # P3: deterministic personalization reasons — empty when neutral/cold-start (additive)
    personalization_reasons: list[str] = Field(default_factory=list)


class RejectedItem(BaseModel):
    """One product eliminated by a hard filter, with its reason."""

    slot: str
    sku: str
    reason: str


class BundleTotals(BaseModel):
    """Aggregate figures for the assembled bundle."""

    price: float
    budget: float | None = None
    delivery_eta_min: int
    budget_exceeded: bool = False


class DecisionTrace(BaseModel):
    """Full audit trail produced by the deterministic engine (INV-04, INV-06, INV-07).

    The Explainer receives ONLY this object — never the raw catalog or IntentSpec.
    """

    intent_id: str
    selected: list[SelectedItem] = Field(default_factory=list)
    rejected: list[RejectedItem] = Field(default_factory=list)
    totals: BundleTotals
    constraints_satisfied: list[str] = Field(default_factory=list)
    time_ms: float = 0.0


class Bundle(BaseModel):
    """The purchase-ready cart returned to the caller."""

    bundle_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    intent_id: str
    items: list[Product] = Field(default_factory=list)
    total_price: float
    trace: DecisionTrace
    explanation: str | None = None          # filled in by the Explainer (app.ai)


# ---------------------------------------------------------------------------
# Personalization contract (P2)
# ---------------------------------------------------------------------------


class PriceRange(BaseModel):
    """Observed price distribution for a user's purchase history."""

    min: float
    max: float
    preferred: float          # median item price across all orders


class RatingRange(BaseModel):
    """Observed rating distribution for a user's purchase history."""

    min: float
    max: float
    preferred: float          # median item rating across all orders


class PreferenceProfile(BaseModel):
    """Derived, statistics-only representation of a user's purchase preferences.

    Produced by ``app.engine.profile.derive_profile``.
    All fields have safe defaults so that an uninitialised (neutral) profile
    silently behaves like the pre-personalization system.

    Invariants
    ----------
    * ``brand_affinity``, ``category_affinity``, ``subcategory_affinity`` are
      normalized frequency weights that sum to 1.0 within each dict
      (empty dict when history is absent).
    * ``price_range`` and ``rating_range`` are None when history is absent.
    * ``avg_spend`` is the mean **per-item** price across all order items
      (None when history is absent).
    * ``is_neutral`` is True only for a completely empty history — it is the
      fast-path flag used by the scorer in P3 to skip all personalization terms
      and reproduce today's behavior identically.
    """

    brand_affinity: dict[str, float] = Field(default_factory=dict)
    category_affinity: dict[str, float] = Field(default_factory=dict)
    subcategory_affinity: dict[str, float] = Field(default_factory=dict)
    price_range: PriceRange | None = None
    avg_spend: float | None = None          # mean per-item price
    rating_range: RatingRange | None = None
    is_neutral: bool = False


# ---------------------------------------------------------------------------
# API request / response models
# ---------------------------------------------------------------------------


class IntentRequest(BaseModel):
    """Payload for POST /intent — accepts all three intent input sources."""

    source: Literal["typed", "page", "ambient"]
    # typed
    raw_input: str | None = None
    # page (invisible storefront)
    url: str | None = None
    html: str | None = None
    # ambient
    event: dict[str, Any] | None = None


class ContextSignalRequest(BaseModel):
    """Payload for POST /intent/context-signal.

    Accepts a pre-extracted intent signal from the context engine
    (magic link or calendar) and builds an IntentSpec directly from the
    structured fields — no second LLM extraction needed.
    """

    intent: str = Field(
        description="High-level intent label from the context engine (e.g. 'recipe', 'fitness').",
    )
    entities: list[str] = Field(
        default_factory=list,
        description="Specific items/ingredients/products extracted by the context engine.",
    )
    event_type: str | None = Field(
        default=None,
        description="Granular event sub-type (e.g. 'birthday', 'trek'). null if unknown.",
    )
    people_count: int | None = Field(
        default=None,
        ge=1,
        description="Number of people involved. Used as servings constraint.",
    )
    source_url: str | None = Field(
        default=None,
        description="Original URL (for magic links). Stored in raw_input for traceability.",
    )
    budget_total: float | None = Field(
        default=None,
        description="Optional budget constraint in USD.",
    )


class IntentResponse(BaseModel):
    """Response for POST /intent."""

    intent_spec: IntentSpec
    bundle: Bundle
    catalog_source: str = Field(
        default="json",
        description="Where the product items were fetched from (dynamo | json).",
    )
    catalog_size: int = Field(
        default=0,
        description="Total number of products in the catalog at time of request.",
    )


class ConfirmRequest(BaseModel):
    """Payload for POST /confirm."""

    bundle_id: str


class ConfirmResponse(BaseModel):
    """Mock order confirmation (INV-08 — no real payment or fulfilment)."""

    order_id: str = Field(default_factory=lambda: f"ORD-{uuid.uuid4().hex[:8].upper()}")
    status: Literal["confirmed", "pending", "failed"] = "confirmed"
    eta: str | None = None          # human-readable ETA, e.g. "30 min"


# ---------------------------------------------------------------------------
# P4 read-endpoint response models
# ---------------------------------------------------------------------------


class ProfileResponse(BaseModel):
    """Response for GET /me/profile — the derived PreferenceProfile + metadata."""

    user_id: str
    profile: PreferenceProfile


class OrdersResponse(BaseModel):
    """Response for GET /me/orders — the user's full order history."""

    user_id: str
    orders: list[Order]
