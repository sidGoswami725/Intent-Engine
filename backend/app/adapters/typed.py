"""app.adapters.typed — convert free-form typed / spoken text into IntentSpec.

Responsibility : thin wrapper around IntentExtractor.  Accepts raw text,
                 delegates parsing to the AI edge, and returns IntentSpec.

MUST NOT       : contain engine logic, product knowledge, or scoring.
                 Raw text MUST NOT pass directly to app.engine (INV-03).
"""

from __future__ import annotations

from app.ai.gateway import LLMGateway
from app.ai.intent_extractor import extract
from app.contracts import IntentSpec


def to_intent(
    raw_input: str,
    gateway: LLMGateway,
    context: dict | None = None,
) -> IntentSpec:
    """Parse *raw_input* typed/spoken text into a validated IntentSpec.

    Parameters
    ----------
    raw_input : str
        The user's free-form need.
    gateway : LLMGateway
        Any LLMGateway implementation (use FakeGateway in tests).
    context : dict | None
        Optional extra metadata forwarded to the extractor (e.g. locale,
        user timezone).  Never contains catalog data.

    Returns
    -------
    IntentSpec
        A fully validated IntentSpec ready for the engine.
    """
    return extract(
        raw_input=raw_input,
        source="typed",
        gateway=gateway,
        context=context,
    )
