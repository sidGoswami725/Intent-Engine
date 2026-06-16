"""tests/test_semantic.py — unit tests for app.engine.semantic.

All tests are offline and deterministic (fixed vectors).
No model calls; no app.ai imports.

Covers:
  1. build_index with normal inputs produces non-empty Index
  2. Empty embeddings dict → empty Index
  3. Products missing from embeddings are silently skipped
  4. semantic_candidates returns correct top-K order (nearest first)
  5. Same query + same index → identical result (determinism)
  6. k > index size → returns all indexed products
  7. k == 0 → returns empty list
  8. Empty index → returns empty list
  9. Zero-norm query vector handled gracefully
 10. Import boundary: app.engine.semantic must not import app.ai or SDKs
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.contracts import Product
from app.engine.semantic import Index, build_index, semantic_candidates


# ---------------------------------------------------------------------------
# Helpers — minimal Product factory
# ---------------------------------------------------------------------------

def _product(id: str, title: str = "") -> Product:
    return Product(
        id=id,
        title=title or id,
        category="electronics",
        subcategory="charger",
        price=9.99,
        rating=4.5,
        review_count=100,
        availability="in_stock",
        delivery_eta_min=30,
    )


def _catalog(n: int) -> list[Product]:
    return [_product(f"p{i}", f"Product {i}") for i in range(n)]


def _embeddings(products: list[Product], dim: int = 4) -> dict[str, list[float]]:
    """Assign each product a distinct unit vector along a different axis."""
    result: dict[str, list[float]] = {}
    for i, p in enumerate(products):
        vec = [0.0] * dim
        vec[i % dim] += 1.0          # simple one-hot-ish vectors
        result[p.id] = vec
    return result


# ---------------------------------------------------------------------------
# 1. Normal build
# ---------------------------------------------------------------------------

def test_build_index_returns_index_type() -> None:
    products = _catalog(3)
    embs = _embeddings(products)
    idx = build_index(products, embs)
    assert isinstance(idx, Index)


def test_build_index_product_count_matches() -> None:
    products = _catalog(5)
    embs = _embeddings(products)
    idx = build_index(products, embs)
    assert len(idx.products) == 5


def test_build_index_matrix_shape() -> None:
    products = _catalog(4)
    embs = _embeddings(products, dim=8)
    idx = build_index(products, embs)
    assert idx.matrix.shape == (4, 8)


# ---------------------------------------------------------------------------
# 2. Empty embeddings
# ---------------------------------------------------------------------------

def test_build_index_empty_embeddings_returns_empty_index() -> None:
    products = _catalog(3)
    idx = build_index(products, {})
    assert len(idx.products) == 0


def test_semantic_candidates_on_empty_index_returns_empty() -> None:
    products = _catalog(3)
    idx = build_index(products, {})
    result = semantic_candidates([1.0, 0.0, 0.0, 0.0], k=3, index=idx)
    assert result == []


# ---------------------------------------------------------------------------
# 3. Products missing from embeddings are skipped
# ---------------------------------------------------------------------------

def test_products_without_embedding_not_indexed() -> None:
    products = _catalog(5)
    # Only embed the first 3
    embs = _embeddings(products[:3])
    idx = build_index(products, embs)
    assert len(idx.products) == 3
    indexed_ids = {p.id for p in idx.products}
    assert "p3" not in indexed_ids
    assert "p4" not in indexed_ids


# ---------------------------------------------------------------------------
# 4. Correct top-K order
# ---------------------------------------------------------------------------

def test_top_1_returns_most_similar_product() -> None:
    """Product p0 has vector [1,0,0,0]; query [1,0,0,0] should return p0."""
    products = _catalog(4)
    embs = {
        "p0": [1.0, 0.0, 0.0, 0.0],
        "p1": [0.0, 1.0, 0.0, 0.0],
        "p2": [0.0, 0.0, 1.0, 0.0],
        "p3": [0.0, 0.0, 0.0, 1.0],
    }
    idx = build_index(products, embs)
    result = semantic_candidates([1.0, 0.0, 0.0, 0.0], k=1, index=idx)
    assert len(result) == 1
    assert result[0].id == "p0"


def test_top_k_order_is_descending_similarity() -> None:
    """Query [0.9, 0.1, 0.0, 0.0] should rank p0 > p1 > p2 = p3."""
    products = _catalog(4)
    embs = {
        "p0": [1.0, 0.0, 0.0, 0.0],   # cos ≈ 0.994
        "p1": [0.0, 1.0, 0.0, 0.0],   # cos ≈ 0.111
        "p2": [0.0, 0.0, 1.0, 0.0],   # cos = 0.0
        "p3": [0.0, 0.0, 0.0, 1.0],   # cos = 0.0
    }
    idx = build_index(products, embs)
    result = semantic_candidates([0.9, 0.1, 0.0, 0.0], k=4, index=idx)
    assert result[0].id == "p0"
    assert result[1].id == "p1"


def test_top_k_correctly_limits_results() -> None:
    products = _catalog(6)
    embs = _embeddings(products, dim=6)
    idx = build_index(products, embs)
    result = semantic_candidates([1.0, 0.0, 0.0, 0.0, 0.0, 0.0], k=3, index=idx)
    assert len(result) == 3


def test_diagonal_vectors_correct_nearest_neighbour() -> None:
    """Each product's vector points along a different axis.
    A query along axis-i should return product-i as nearest."""
    dim = 5
    products = _catalog(dim)
    embs: dict[str, list[float]] = {}
    for i, p in enumerate(products):
        vec = [0.0] * dim
        vec[i] = 1.0
        embs[p.id] = vec
    idx = build_index(products, embs)

    for target_i in range(dim):
        query = [0.0] * dim
        query[target_i] = 1.0
        result = semantic_candidates(query, k=1, index=idx)
        assert result[0].id == f"p{target_i}", (
            f"Query along axis {target_i} should return p{target_i}, "
            f"got {result[0].id}"
        )


# ---------------------------------------------------------------------------
# 5. Determinism
# ---------------------------------------------------------------------------

def test_same_query_returns_same_result_twice() -> None:
    products = _catalog(10)
    embs = _embeddings(products, dim=8)
    idx = build_index(products, embs)
    query = [0.5, 0.5, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    r1 = [p.id for p in semantic_candidates(query, k=5, index=idx)]
    r2 = [p.id for p in semantic_candidates(query, k=5, index=idx)]
    assert r1 == r2


def test_order_stable_across_catalog_orderings() -> None:
    """Index order should not affect which product is ranked first for a clear query."""
    products_fwd = _catalog(4)
    products_rev = list(reversed(products_fwd))
    embs = {
        "p0": [1.0, 0.0, 0.0, 0.0],
        "p1": [0.0, 1.0, 0.0, 0.0],
        "p2": [0.0, 0.0, 1.0, 0.0],
        "p3": [0.0, 0.0, 0.0, 1.0],
    }
    idx_fwd = build_index(products_fwd, embs)
    idx_rev = build_index(products_rev, embs)
    query = [1.0, 0.0, 0.0, 0.0]
    assert semantic_candidates(query, k=1, index=idx_fwd)[0].id == "p0"
    assert semantic_candidates(query, k=1, index=idx_rev)[0].id == "p0"


# ---------------------------------------------------------------------------
# 6. k > index size
# ---------------------------------------------------------------------------

def test_k_larger_than_index_returns_all() -> None:
    products = _catalog(3)
    embs = _embeddings(products)
    idx = build_index(products, embs)
    result = semantic_candidates([1.0, 0.0, 0.0, 0.0], k=100, index=idx)
    assert len(result) == 3


# ---------------------------------------------------------------------------
# 7. k == 0
# ---------------------------------------------------------------------------

def test_k_zero_returns_empty_list() -> None:
    products = _catalog(3)
    embs = _embeddings(products)
    idx = build_index(products, embs)
    result = semantic_candidates([1.0, 0.0, 0.0, 0.0], k=0, index=idx)
    assert result == []


# ---------------------------------------------------------------------------
# 8. Empty index after build
# ---------------------------------------------------------------------------

def test_empty_catalog_returns_empty_index_and_empty_candidates() -> None:
    idx = build_index([], {})
    assert len(idx.products) == 0
    result = semantic_candidates([1.0, 0.0], k=5, index=idx)
    assert result == []


# ---------------------------------------------------------------------------
# 9. Zero-norm query vector handled gracefully
# ---------------------------------------------------------------------------

def test_zero_query_vector_does_not_crash() -> None:
    products = _catalog(3)
    embs = _embeddings(products)
    idx = build_index(products, embs)
    result = semantic_candidates([0.0, 0.0, 0.0, 0.0], k=2, index=idx)
    # Result is valid (may be any order due to all-zero scores) — no exception
    assert isinstance(result, list)
    assert len(result) <= 2


# ---------------------------------------------------------------------------
# 10. Import boundary: semantic.py must not import app.ai or forbidden SDKs
# ---------------------------------------------------------------------------

def test_semantic_module_does_not_import_app_ai_or_sdks() -> None:
    """AST-scan app/engine/semantic.py for forbidden imports (mirrors test_boundaries.py)."""
    semantic_path = (
        Path(__file__).parent.parent / "app" / "engine" / "semantic.py"
    )
    source = semantic_path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    FORBIDDEN = (
        "app.ai", "anthropic", "openai",
        "google.generativeai", "httpx", "requests", "aiohttp",
    )
    violations: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                for f in FORBIDDEN:
                    if alias.name == f or alias.name.startswith(f + "."):
                        violations.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            for f in FORBIDDEN:
                if node.module == f or node.module.startswith(f + "."):
                    violations.append(node.module)

    assert not violations, (
        f"app/engine/semantic.py imports forbidden modules: {violations}"
    )


# ---------------------------------------------------------------------------
# 11. Integration: build_index with real catalog + stub embeddings
# ---------------------------------------------------------------------------

def test_build_and_query_real_catalog_slice() -> None:
    """Use a slice of the real catalog to confirm end-to-end plumbing."""
    from app.catalog.loader import load_catalog
    load_catalog.cache_clear()
    all_products = load_catalog()

    # Take first 20 products and create synthetic embeddings for them
    products = all_products[:20]
    dim = 8
    embs: dict[str, list[float]] = {}
    for i, p in enumerate(products):
        vec = [0.0] * dim
        vec[i % dim] += 1.0
        embs[p.id] = vec

    idx = build_index(products, embs)
    assert len(idx.products) == 20

    # A query along axis-0 should return a product whose vector has a large
    # component along axis-0 (i.e. product at index 0, 8, 16)
    query = [1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    result = semantic_candidates(query, k=3, index=idx)
    assert len(result) == 3
    # All returned items must be real Products
    from app.contracts import Product as ProductModel
    for p in result:
        assert isinstance(p, ProductModel)
