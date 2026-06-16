"""tests/test_query_cache.py — tests for the query embedding cache."""

from __future__ import annotations

import pytest

from app.retrieval.query_cache import (
    QUERY_CACHE_MAX_ENTRIES,
    cache_stats,
    clear_cache,
    get_or_embed,
)


@pytest.fixture(autouse=True)
def reset_cache():
    clear_cache()
    yield
    clear_cache()


def _counter_embed():
    calls = {"n": 0}
    def embed(text: str) -> list[float]:
        calls["n"] += 1
        return [float(i) for i in range(4)]
    return embed, calls


def test_cache_miss_calls_embed_fn() -> None:
    embed, calls = _counter_embed()
    get_or_embed("hello", embed)
    assert calls["n"] == 1


def test_cache_hit_does_not_call_embed_fn() -> None:
    embed, calls = _counter_embed()
    get_or_embed("hello", embed)
    get_or_embed("hello", embed)
    assert calls["n"] == 1


def test_different_texts_each_call_embed_fn() -> None:
    embed, calls = _counter_embed()
    get_or_embed("text one", embed)
    get_or_embed("text two", embed)
    assert calls["n"] == 2


def test_returns_correct_vector() -> None:
    embed_fn = lambda t: [1.0, 2.0, 3.0]
    result = get_or_embed("query", embed_fn)
    assert result == [1.0, 2.0, 3.0]


def test_returns_copy_not_reference() -> None:
    embed_fn = lambda t: [1.0, 2.0, 3.0]
    v1 = get_or_embed("q", embed_fn)
    v2 = get_or_embed("q", embed_fn)
    v1[0] = 999.0
    assert v2[0] == 1.0  # must not be affected


def test_cache_stats_hits_and_misses() -> None:
    embed_fn = lambda t: [0.0]
    get_or_embed("a", embed_fn)
    get_or_embed("a", embed_fn)
    get_or_embed("b", embed_fn)
    stats = cache_stats()
    assert stats["hits"]   == 1
    assert stats["misses"] == 2
    assert stats["size"]   == 2


def test_clear_cache_resets_stats() -> None:
    embed_fn = lambda t: [0.0]
    get_or_embed("x", embed_fn)
    clear_cache()
    stats = cache_stats()
    assert stats["hits"] == 0
    assert stats["misses"] == 0
    assert stats["size"] == 0


def test_lru_eviction_when_max_exceeded() -> None:
    embed_fn = lambda t: [0.1]
    # Fill cache to max + 1
    for i in range(QUERY_CACHE_MAX_ENTRIES + 1):
        get_or_embed(f"text_{i}", embed_fn)
    stats = cache_stats()
    assert stats["size"] <= QUERY_CACHE_MAX_ENTRIES


def test_cache_is_independent_per_text() -> None:
    results = {}
    def embed_fn(text: str) -> list[float]:
        return [float(ord(c)) for c in text[:4].ljust(4)]
    for t in ("abc", "def", "ghi"):
        results[t] = get_or_embed(t, embed_fn)
    assert results["abc"] != results["def"]
    assert results["abc"] != results["ghi"]
