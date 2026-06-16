"""app.catalog.embeddings_loader — load precomputed product embeddings into memory.

Responsibility : read embeddings.json once at startup and expose it as a
                 module-level singleton, mirroring the loader.py pattern.

MUST NOT       : call any embedding model, import app.ai, or mutate the map
                 at runtime.  Embeddings are PRECOMPUTED OFFLINE by
                 scripts/build_embeddings.py.

Usage
-----
    from app.catalog.embeddings_loader import load_embeddings

    vectors: dict[str, list[float]] = load_embeddings()
    vec = vectors["sku_charger_96w_usbc"]   # list[float]

If embeddings.json does not exist (e.g. first run before build_embeddings.py
has been executed), load_embeddings() returns an empty dict rather than
raising — callers must handle the empty case gracefully.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

_EMBEDDINGS_PATH = Path(__file__).parent / "embeddings.json"


@lru_cache(maxsize=1)
def load_embeddings() -> dict[str, list[float]]:
    """Return the precomputed embeddings map { product_id: vector }.

    Called once; subsequent calls return the cached dict (lru_cache maxsize=1).

    Returns an empty dict if embeddings.json does not exist, allowing the
    application to start even when embeddings have not been precomputed yet.
    The semantic retrieval layer is responsible for handling the empty case
    (e.g. fall back to keyword retrieval).
    """
    if not _EMBEDDINGS_PATH.exists():
        return {}
    raw: dict[str, list[float]] = json.loads(
        _EMBEDDINGS_PATH.read_text(encoding="utf-8")
    )
    return raw
