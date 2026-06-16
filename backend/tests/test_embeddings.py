"""tests/test_embeddings.py — unit tests for the embedding precompute pipeline.

All tests are offline and use FakeGateway.  No Bedrock calls.

Covers:
  1. build_embedding_input() produces a non-empty string from a product dict
  2. FakeGateway produces a vector for every product (count == product count)
  3. All vectors have consistent dimensionality
  4. The pipeline is idempotent (re-running skips already-embedded products)
  5. Resume: products already in the file are not re-embedded
  6. embeddings_loader.load_embeddings() returns the pre-built file
  7. Empty-file graceful degradation — loader returns {} when file absent
  8. build_embedding_input covers title, description, subcategory, tags
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from app.ai.gateway import FakeGateway
from app.catalog.loader import load_catalog


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _small_catalog() -> list[dict]:
    """Return a tiny slice of the real catalog as raw dicts."""
    products = load_catalog()
    # Use the first 10 products for speed
    return [p.model_dump() for p in products[:10]]


# ---------------------------------------------------------------------------
# 1. build_embedding_input
# ---------------------------------------------------------------------------

from scripts.build_embeddings import build_embedding_input


def test_embedding_input_contains_title() -> None:
    product = {"id": "p1", "title": "Anker 96W Charger", "description": "",
               "subcategory": "charger", "tags": ["usb-c", "charging"]}
    text = build_embedding_input(product)
    assert "Anker 96W Charger" in text


def test_embedding_input_contains_description() -> None:
    product = {"id": "p1", "title": "T", "description": "Fast USB-C wall charger",
               "subcategory": "charger", "tags": []}
    text = build_embedding_input(product)
    assert "Fast USB-C wall charger" in text


def test_embedding_input_contains_subcategory() -> None:
    product = {"id": "p1", "title": "T", "description": "",
               "subcategory": "pasta", "tags": []}
    text = build_embedding_input(product)
    assert "pasta" in text


def test_embedding_input_contains_tags() -> None:
    product = {"id": "p1", "title": "T", "description": "",
               "subcategory": "charger", "tags": ["usb-c", "gan", "96w"]}
    text = build_embedding_input(product)
    assert "usb-c" in text
    assert "gan" in text


def test_embedding_input_non_empty_for_minimal_product() -> None:
    product = {"id": "p1", "title": "Minimal", "description": "",
               "subcategory": "other", "tags": []}
    text = build_embedding_input(product)
    assert len(text) > 0


def test_embedding_input_deterministic() -> None:
    product = {"id": "p1", "title": "X", "description": "desc",
               "subcategory": "sub", "tags": ["a", "b"]}
    assert build_embedding_input(product) == build_embedding_input(product)


# ---------------------------------------------------------------------------
# 2 + 3. FakeGateway produces correct count and consistent dimensionality
# ---------------------------------------------------------------------------

from scripts.build_embeddings import build_embeddings


def test_fake_embedding_count_equals_product_count() -> None:
    """vector count must equal the number of products in the catalog slice."""
    catalog = _small_catalog()
    with tempfile.TemporaryDirectory() as tmp:
        emb_path = Path(tmp) / "embeddings.json"
        # Build a tiny catalog file
        catalog_path = Path(tmp) / "catalog.json"
        catalog_path.write_text(json.dumps(catalog), encoding="utf-8")

        stub_vector = [0.1, 0.2, 0.3, 0.4]
        import os
        os.environ["LLM_PROVIDER"] = "fake"

        # Monkey-patch build_gateway to return FakeGateway with stub
        import app.ai.gateway as gw_mod
        original_build = gw_mod.build_gateway

        def _fake_build(*args, **kwargs):
            return FakeGateway(embed_fixture=stub_vector)

        gw_mod.build_gateway = _fake_build
        try:
            result = build_embeddings(
                provider="fake",
                batch_size=5,
                embeddings_path=emb_path,
                catalog_path=catalog_path,
                verbose=False,
            )
        finally:
            gw_mod.build_gateway = original_build

        assert len(result) == len(catalog), (
            f"Expected {len(catalog)} embeddings, got {len(result)}"
        )


def test_all_vectors_same_dimensionality() -> None:
    """All vectors in the file written by FakeGateway must have the same length."""
    catalog = _small_catalog()
    stub_dim = 6
    stub_vector = [float(i) / 10 for i in range(stub_dim)]

    with tempfile.TemporaryDirectory() as tmp:
        emb_path = Path(tmp) / "embeddings.json"
        catalog_path = Path(tmp) / "catalog.json"
        catalog_path.write_text(json.dumps(catalog), encoding="utf-8")

        import app.ai.gateway as gw_mod
        original_build = gw_mod.build_gateway

        def _fake_build(*args, **kwargs):
            return FakeGateway(embed_fixture=stub_vector)

        gw_mod.build_gateway = _fake_build
        try:
            result = build_embeddings(
                provider="fake",
                batch_size=5,
                embeddings_path=emb_path,
                catalog_path=catalog_path,
                verbose=False,
            )
        finally:
            gw_mod.build_gateway = original_build

        dims = {len(v) for v in result.values()}
        assert len(dims) == 1, f"Inconsistent vector dimensions: {dims}"
        assert dims.pop() == stub_dim


# ---------------------------------------------------------------------------
# 4. Idempotency — re-running skips already-embedded products
# ---------------------------------------------------------------------------

def test_idempotent_reruns_skip_existing() -> None:
    """Running build_embeddings twice must not re-embed products from the first run."""
    catalog = _small_catalog()[:4]  # tiny slice

    with tempfile.TemporaryDirectory() as tmp:
        emb_path = Path(tmp) / "embeddings.json"
        catalog_path = Path(tmp) / "catalog.json"
        catalog_path.write_text(json.dumps(catalog), encoding="utf-8")

        call_counter = {"n": 0}

        import app.ai.gateway as gw_mod
        original_build = gw_mod.build_gateway

        class _CountingFake(FakeGateway):
            def embed(self, text: str) -> list[float]:
                call_counter["n"] += 1
                return super().embed(text)

        def _fake_build(*args, **kwargs):
            return _CountingFake(embed_fixture=[0.1, 0.2])

        gw_mod.build_gateway = _fake_build
        try:
            # First run
            build_embeddings(
                provider="fake", batch_size=10,
                embeddings_path=emb_path, catalog_path=catalog_path, verbose=False
            )
            calls_after_first = call_counter["n"]
            assert calls_after_first == len(catalog)

            # Second run — must make zero additional embed() calls
            build_embeddings(
                provider="fake", batch_size=10,
                embeddings_path=emb_path, catalog_path=catalog_path, verbose=False
            )
            assert call_counter["n"] == calls_after_first, (
                "Second run re-embedded already-present products"
            )
        finally:
            gw_mod.build_gateway = original_build


# ---------------------------------------------------------------------------
# 5. Resume — partial file is extended, not overwritten
# ---------------------------------------------------------------------------

def test_resume_embeds_only_missing_products() -> None:
    """If only 2 of 4 products are pre-embedded, only the remaining 2 are called."""
    catalog = _small_catalog()[:4]

    with tempfile.TemporaryDirectory() as tmp:
        emb_path = Path(tmp) / "embeddings.json"
        catalog_path = Path(tmp) / "catalog.json"
        catalog_path.write_text(json.dumps(catalog), encoding="utf-8")

        # Pre-populate 2 embeddings
        pre_embedded = {
            catalog[0]["id"]: [0.9, 0.8],
            catalog[1]["id"]: [0.7, 0.6],
        }
        emb_path.write_text(json.dumps(pre_embedded), encoding="utf-8")

        call_counter = {"n": 0}

        import app.ai.gateway as gw_mod
        original_build = gw_mod.build_gateway

        class _CountingFake(FakeGateway):
            def embed(self, text: str) -> list[float]:
                call_counter["n"] += 1
                return [0.1, 0.2]

        gw_mod.build_gateway = _fake_build = lambda *a, **kw: _CountingFake()
        try:
            result = build_embeddings(
                provider="fake", batch_size=10,
                embeddings_path=emb_path, catalog_path=catalog_path, verbose=False
            )
        finally:
            gw_mod.build_gateway = original_build

        # Only 2 new products should have been embedded
        assert call_counter["n"] == 2, (
            f"Expected 2 embed calls (2 missing), got {call_counter['n']}"
        )
        # Final map should contain all 4
        assert len(result) == 4
        # Pre-embedded vectors must be preserved verbatim
        assert result[catalog[0]["id"]] == [0.9, 0.8]
        assert result[catalog[1]["id"]] == [0.7, 0.6]


# ---------------------------------------------------------------------------
# 6. embeddings_loader.load_embeddings() reads the pre-built file
# ---------------------------------------------------------------------------

def test_embeddings_loader_returns_dict() -> None:
    from app.catalog.embeddings_loader import load_embeddings
    load_embeddings.cache_clear()
    vectors = load_embeddings()
    assert isinstance(vectors, dict)


def test_embeddings_loader_keys_are_strings() -> None:
    from app.catalog.embeddings_loader import load_embeddings
    load_embeddings.cache_clear()
    vectors = load_embeddings()
    if vectors:
        for k in vectors:
            assert isinstance(k, str)


def test_embeddings_loader_values_are_float_lists() -> None:
    from app.catalog.embeddings_loader import load_embeddings
    load_embeddings.cache_clear()
    vectors = load_embeddings()
    if vectors:
        sample_key = next(iter(vectors))
        vec = vectors[sample_key]
        assert isinstance(vec, list)
        assert all(isinstance(v, float) for v in vec)


def test_embeddings_count_matches_catalog_when_file_present() -> None:
    """If embeddings.json was built with FakeGateway for the full catalog,
    the count must equal the catalog size."""
    from app.catalog.embeddings_loader import load_embeddings
    load_embeddings.cache_clear()
    vectors = load_embeddings()
    if not vectors:
        pytest.skip("embeddings.json not present — run build_embeddings.py first")
    catalog = load_catalog()
    assert len(vectors) == len(catalog), (
        f"Embedding count {len(vectors)} != catalog count {len(catalog)}"
    )


def test_embeddings_loader_is_cached() -> None:
    from app.catalog.embeddings_loader import load_embeddings
    load_embeddings.cache_clear()
    a = load_embeddings()
    b = load_embeddings()
    assert a is b  # same object — lru_cache


# ---------------------------------------------------------------------------
# 7. Graceful degradation — missing embeddings.json returns {}
# ---------------------------------------------------------------------------

def test_embeddings_loader_returns_empty_dict_when_file_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.catalog import embeddings_loader
    monkeypatch.setattr(embeddings_loader, "_EMBEDDINGS_PATH", Path("/nonexistent/path.json"))
    embeddings_loader.load_embeddings.cache_clear()
    vectors = embeddings_loader.load_embeddings()
    assert vectors == {}
    embeddings_loader.load_embeddings.cache_clear()  # restore for other tests


# ---------------------------------------------------------------------------
# 8. Real catalog products all have embedding entries (when file exists)
# ---------------------------------------------------------------------------

def test_all_catalog_products_have_embedding_entry() -> None:
    from app.catalog.embeddings_loader import load_embeddings
    load_embeddings.cache_clear()
    vectors = load_embeddings()
    if not vectors:
        pytest.skip("embeddings.json not present")
    catalog = load_catalog()
    missing = [p.id for p in catalog if p.id not in vectors]
    assert not missing, (
        f"{len(missing)} products have no embedding: {missing[:5]}"
    )


def test_embeddings_dimensionality_is_consistent() -> None:
    """All stored vectors must have the same length."""
    from app.catalog.embeddings_loader import load_embeddings
    load_embeddings.cache_clear()
    vectors = load_embeddings()
    if not vectors:
        pytest.skip("embeddings.json not present")
    dims = {len(v) for v in vectors.values()}
    assert len(dims) == 1, f"Inconsistent embedding dimensions: {dims}"
