"""app.contracts — Pydantic v2 typed models (IntentSpec, Product, DecisionTrace, …).

Responsibility : define the shared data contract used by every layer.
MUST NOT       : contain business logic, I/O, LLM calls, or imports from app.engine / app.ai.
"""

from app.contracts.models import (
    Bundle,
    BundleTemplate,
    BundleTotals,
    CompatibilityTarget,
    ConfirmRequest,
    ConfirmResponse,
    ContextSignalRequest,
    Constraints,
    DecisionTrace,
    IntentRequest,
    IntentResponse,
    IntentSpec,
    Order,
    OrderItem,
    OrdersResponse,
    PreferenceProfile,
    PriceRange,
    Product,
    ProfileResponse,
    RatingRange,
    RejectedItem,
    SelectedItem,
    Slot,
    User,
)

__all__ = [
    "Bundle",
    "BundleTemplate",
    "BundleTotals",
    "CompatibilityTarget",
    "ConfirmRequest",
    "ConfirmResponse",
    "ContextSignalRequest",
    "Constraints",
    "DecisionTrace",
    "IntentRequest",
    "IntentResponse",
    "IntentSpec",
    "Order",
    "OrderItem",
    "OrdersResponse",
    "PreferenceProfile",
    "PriceRange",
    "Product",
    "ProfileResponse",
    "RatingRange",
    "RejectedItem",
    "SelectedItem",
    "Slot",
    "User",
]
