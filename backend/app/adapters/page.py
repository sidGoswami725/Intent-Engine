"""app.adapters.page — Invisible Storefront: page content → IntentSpec.

Responsibility : accept a URL or pasted HTML string, extract recipe information
                 from the page text using the AI layer, and map it to an
                 IntentSpec with goal_type="recipe".

MUST NOT       : select products, name SKUs, or import app.engine / app.catalog.
                 The AI parses content only — it does not make product decisions.
                 Page HTML is accepted as a string so the demo works without live
                 network access (cache the HTML, pass it in directly).
                 Raw HTML/URL MUST NOT flow into app.engine (INV-03).

Demo-safety rule (master-plan Section 6):
  Pass *html* directly for cached demos.  Live URL fetching is best-effort and
  will raise PageFetchError if unavailable — always have cached HTML as fallback.
"""

from __future__ import annotations

import re
from typing import Any

from app.ai.gateway import LLMGateway
from app.ai.prompts import PAGE_RECIPE_EXTRACTOR_SCHEMA, PAGE_RECIPE_EXTRACTOR_SYSTEM
from app.contracts import IntentSpec
from app.contracts.models import Constraints


class PageFetchError(RuntimeError):
    """Raised when a live URL cannot be fetched."""


# ---------------------------------------------------------------------------
# HTML → plain text (minimal, no external deps)
# ---------------------------------------------------------------------------

def _strip_html(html: str) -> str:
    """Strip HTML tags and decode a handful of common entities.

    Intentionally minimal — we only need readable text for the LLM, not a
    perfect render.
    """
    # Remove <script> and <style> blocks entirely
    html = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.DOTALL | re.IGNORECASE)
    # Remove all remaining tags
    text = re.sub(r"<[^>]+>", " ", html)
    # Decode a few common HTML entities
    for entity, char in [("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"),
                          ("&nbsp;", " "), ("&#39;", "'"), ("&quot;", '"')]:
        text = text.replace(entity, char)
    # Collapse whitespace
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------------------
# URL fetching — best-effort, raises PageFetchError on failure
# ---------------------------------------------------------------------------

def _fetch_url(url: str) -> str:
    """Fetch *url* and return the HTML body as a string.

    Uses the stdlib only (urllib) to avoid adding dependencies.
    Raises PageFetchError on any network or HTTP error.
    """
    try:
        import urllib.request  # stdlib — NOT an HTTP client SDK (INV-01 covers model SDKs)
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; IntentEngine/1.0)"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception as exc:
        raise PageFetchError(f"Could not fetch '{url}': {exc}") from exc


# ---------------------------------------------------------------------------
# Recipe dict → IntentSpec mapping (deterministic, no AI)
# ---------------------------------------------------------------------------

def _recipe_to_intent_spec(recipe: dict[str, Any], raw_input: str) -> IntentSpec:
    """Map a parsed recipe dict (from the AI) into a valid IntentSpec.

    This mapping is deterministic rule-based code — the AI only produced the
    recipe dict; all field mapping is done here.
    """
    recipe_name: str = recipe.get("recipe_name", "recipe from page")
    servings: int | None = recipe.get("servings")
    dietary_flags: list[str] = recipe.get("dietary_flags") or []
    owned_items: list[str] = recipe.get("owned_items") or []

    return IntentSpec(
        source="page",
        raw_input=raw_input,
        goal_type="recipe",
        category="grocery",
        attributes={
            "dish": recipe_name,
            "template_id": "recipe_pasta_pomodoro",   # default recipe template
            "ingredients": recipe.get("ingredients", []),
        },
        constraints=Constraints(
            dietary=dietary_flags,
            servings=servings,
        ),
        owned_items=owned_items,
        urgency="medium",
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def to_intent(
    url_or_html: str,
    gateway: LLMGateway,
) -> IntentSpec:
    """Convert a URL or pasted HTML string into a recipe IntentSpec.

    Parameters
    ----------
    url_or_html : str
        Either a URL (starts with "http") or a raw HTML/text string.
        For demo reliability, pass the cached HTML string directly.
    gateway : LLMGateway
        Any LLMGateway implementation (use FakeGateway in tests).

    Returns
    -------
    IntentSpec
        goal_type="recipe", category="grocery", with constraints.dietary and
        constraints.servings populated from the page if found.
    """
    # Determine whether we have a URL or inline content
    if url_or_html.strip().lower().startswith("http"):
        html = _fetch_url(url_or_html)
        raw_input = url_or_html
    else:
        html = url_or_html
        raw_input = "page content"

    # Strip tags to reduce token count for the model
    page_text = _strip_html(html)
    # Truncate to a safe token budget (~6000 chars ≈ ~1500 tokens)
    page_text = page_text[:6000]

    # AI call: parse page text into a structured recipe dict (content only,
    # no product selection — the model never sees the catalog)
    recipe: dict[str, Any] = gateway.complete_json(
        system=PAGE_RECIPE_EXTRACTOR_SYSTEM,
        user=f"Page content:\n\n{page_text}",
        schema=PAGE_RECIPE_EXTRACTOR_SCHEMA,
    )

    return _recipe_to_intent_spec(recipe, raw_input)
