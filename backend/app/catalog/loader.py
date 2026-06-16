"""app.catalog.loader — loads catalog.json and templates.json into memory once at startup.

Responsibility : parse JSON files into validated Pydantic models; expose them as
                 module-level singletons so every import gets the same in-memory objects.
MUST NOT       : mutate catalog data after load, make LLM calls, or import app.ai / app.engine.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from app.contracts import BundleTemplate, Product

_CATALOG_DIR = Path(__file__).parent
# Prefer the full expanded catalog; fall back to the seed catalog for tests
# that run before the full catalog is generated.
_CATALOG_PATH = (
    _CATALOG_DIR / "catalog.json"
    if (_CATALOG_DIR / "catalog.json").exists()
    else _CATALOG_DIR / "seed_catalog.json"
)
_TEMPLATES_PATH = _CATALOG_DIR / "templates.json"
_COMPAT_RULES_PATH = _CATALOG_DIR / "compat_rules.json"


@lru_cache(maxsize=1)
def load_catalog() -> list[Product]:
    """Parse seed_catalog.json and return a validated, immutable list of Products.

    Called once; subsequent calls return the cached list (lru_cache maxsize=1).
    Raises FileNotFoundError if the catalog file is missing.
    Raises pydantic.ValidationError if any row fails schema validation.
    """
    raw: list[dict] = json.loads(_CATALOG_PATH.read_text(encoding="utf-8"))
    return [Product.model_validate(row) for row in raw]


@lru_cache(maxsize=1)
def load_templates() -> list[BundleTemplate]:
    """Parse templates.json and return a validated, immutable list of BundleTemplates.

    Called once; subsequent calls return the cached list (lru_cache maxsize=1).
    Raises FileNotFoundError if the templates file is missing.
    Raises pydantic.ValidationError if any row fails schema validation.
    """
    raw: list[dict] = json.loads(_TEMPLATES_PATH.read_text(encoding="utf-8"))
    return [BundleTemplate.model_validate(row) for row in raw]
