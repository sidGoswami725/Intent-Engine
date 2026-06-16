"""
api/schemas/response.py

Pydantic response models for every API endpoint.

ALL context sources MUST return IntentResponse — the downstream
consumer only ever sees this single, stable schema.
"""

from pydantic import BaseModel, Field, field_validator
from typing import List, Optional

from api.schemas.enums import ContextSource


class IntentResponse(BaseModel):
    """
    The canonical, source-agnostic intent extraction result.

    This is the ONLY output schema emitted by the Context Engine,
    regardless of whether the input came from a browser, calendar,
    or any future source.
    """

    source: ContextSource = Field(
        ...,
        description="The context source that produced this signal.",
    )
    intent: str = Field(
        ...,
        description="The high-level shopping intent inferred from the context (LLM-determined).",
    )
    entities: List[str] = Field(
        default_factory=list,
        description="Specific items / ingredients / products extracted from the context.",
        examples=[["paneer", "butter", "cream"]],
    )
    event_type: Optional[str] = Field(
        default=None,
        description="Granular event sub-type, freely determined by the LLM.",
    )
    people_count: Optional[int] = Field(
        default=None,
        ge=1,
        description="Number of people involved in the event (when extractable).",
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Model confidence in this extraction, normalised to [0, 1].",
    )

    @field_validator("confidence")
    @classmethod
    def round_confidence(cls, v: float) -> float:
        return round(v, 4)

    model_config = {
        "json_schema_extra": {
            "example": {
                "source": "browser",
                "intent": "recipe",
                "entities": ["paneer", "butter", "cream"],
                "event_type": None,
                "people_count": None,
                "confidence": 0.95,
            }
        }
    }


class HealthResponse(BaseModel):
    """Response for the /health liveness probe."""

    status: str = Field(default="healthy")
    provider: Optional[str] = Field(
        default=None,
        description="Active LLM provider name.",
    )
    model: Optional[str] = Field(
        default=None,
        description="Active model identifier.",
    )