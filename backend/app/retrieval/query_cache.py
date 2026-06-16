"""app.retrieval.query_cache — memoize query embedding generation.

Responsibility : cache embedding vectors keyed by the exact need string so
                 that repeated identical queries (e.g. demo replays, retries)
                 never incur a second Titan API call.

MUST NOT       : cache retrieval results, candidates, or bundles — only the
                 raw embedding vector.  Retrieval behaviour is always
                 deterministic and governed by the engine.
                 Must not import app.engine or app.ai providers directly.

Design:
  - Thread-safe via a simple lock around a plain dict.
  - TTL is intentional absent: vectors are content-addressed (same text →
    same vector from Titan), so stale entries are impossible within a session.
  - The cache is process-scoped (reset on server restart), which is correct —
    we do NOT want to persist stale pre-Titan-update embeddings across deploys.
  - Cache size is bounded by QUERY_CACHE_MAX_ENTRIES (default 1024).
    LRU eviction drops the oldest entry when the limit is reached.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Callable

# Maximum number of distinct query strings to keep in cache.
# At 1024 floats per vector (Titan v2) × 4 bytes ≈ 4 KB per entry,
# 1024 entries ≈ 4 MB — well within acceptable memory bounds.
QUERY_CACHE_MAX_ENTRIES: int = 1024

_lock = threading.Lock()
_cache: OrderedDict[str, list[float]] = OrderedDict()
_hits: int = 0
_misses: int = 0


def get_or_embed(
    text: str,
    embed_fn: Callable[[str], list[float]],
) -> list[float]:
    """Return the cached embedding for *text*, or call *embed_fn* and cache it.

    Parameters
    ----------
    text:
        The query / need string to embed.
    embed_fn:
        A callable that takes a string and returns a list[float] embedding
        vector.  Typically ``gateway.embed``.  Called at most once per unique
        *text* value within the process lifetime.

    Returns
    -------
    list[float]
        The embedding vector for *text*.
    """
    global _hits, _misses

    with _lock:
        if text in _cache:
            _hits += 1
            _cache.move_to_end(text)           # LRU: mark as recently used
            return list(_cache[text])          # return a copy

    # Cache miss — call the embedding function outside the lock to allow
    # concurrent embedding calls for different texts.
    vector = embed_fn(text)

    with _lock:
        _misses += 1
        # Another thread may have written the same key while we were embedding;
        # that's fine — overwrite with the freshly computed value.
        _cache[text] = list(vector)
        _cache.move_to_end(text)
        # Evict oldest entry if over limit
        if len(_cache) > QUERY_CACHE_MAX_ENTRIES:
            _cache.popitem(last=False)

    return list(vector)


def cache_stats() -> dict[str, int]:
    """Return a snapshot of cache hit/miss/size statistics."""
    with _lock:
        return {"hits": _hits, "misses": _misses, "size": len(_cache)}


def clear_cache() -> None:
    """Clear the cache and reset counters.  Used in tests and after redeployment."""
    global _hits, _misses
    with _lock:
        _cache.clear()
        _hits = 0
        _misses = 0
