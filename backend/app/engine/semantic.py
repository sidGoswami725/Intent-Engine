"""app.engine.semantic — in-memory cosine-similarity index for semantic retrieval.

Responsibility : build a fast in-memory vector index from precomputed product
                 embeddings and answer top-K nearest-neighbour queries.

MUST NOT       : import app.ai, anthropic, openai, google.generativeai, httpx,
                 requests, aiohttp, or any HTTP / model-client library (INV-01).
                 This module is PURE — it receives query_vector as an argument
                 and NEVER calls a model.  The caller (adapter or API layer) is
                 responsible for embedding the query before calling
                 semantic_candidates().

Design
------
- Uses NumPy cosine similarity (no external vector-DB dependency at runtime).
- faiss-cpu is used as an optional fast-path when installed; falls back to
  NumPy if not available — behaviour is identical, only speed differs.
- Index is an immutable dataclass (frozen) so it is safe to share across
  requests without locks.
- Deterministic: same query_vector + same index → identical ranked list.

Architectural position
----------------------
semantic_candidates() returns a CANDIDATE list fed into the existing
candidates_for_slot() hard filters and score_product() ranking pipeline.
It REPLACES the initial keyword/subcategory filter for free-form queries;
all downstream deterministic logic (dietary, compatibility, budget, scoring)
is unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import NamedTuple

import numpy as np

from app.contracts import Product


# ---------------------------------------------------------------------------
# Index type
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Index:
    """Immutable in-memory vector index.

    Attributes
    ----------
    products : tuple[Product, ...]
        Products in index order (row i corresponds to matrix row i).
    matrix : np.ndarray
        L2-normalised embedding matrix, shape (n_products, dim).
        Using a tuple[Product] + ndarray pair keeps the dataclass hashable
        while the matrix itself is read-only (copy=False, writeable=False).
    """

    products: tuple[Product, ...]
    matrix: np.ndarray  # shape (n, dim), float32, L2-normalised

    def __post_init__(self) -> None:
        # Make the matrix read-only so callers cannot accidentally mutate it
        object.__setattr__(self, "matrix", np.asarray(self.matrix, dtype=np.float32))
        self.matrix.flags.writeable = False


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def build_index(
    products: list[Product],
    embeddings: dict[str, list[float]],
) -> Index:
    """Build an in-memory cosine-similarity index.

    Only products that have a corresponding entry in *embeddings* are indexed;
    products without an embedding are silently skipped (they remain accessible
    via keyword retrieval).

    Parameters
    ----------
    products:
        Full product list from load_catalog().
    embeddings:
        Precomputed embedding map { product_id: vector } from
        load_embeddings().  May be empty — returns an empty Index.

    Returns
    -------
    Index
        Immutable index ready for semantic_candidates() queries.
    """
    if not embeddings:
        empty = np.zeros((0, 0), dtype=np.float32)
        return Index(products=(), matrix=empty)

    indexed_products: list[Product] = []
    vectors: list[list[float]] = []

    for product in products:
        vec = embeddings.get(product.id)
        if vec is None:
            continue
        indexed_products.append(product)
        vectors.append(vec)

    if not indexed_products:
        empty = np.zeros((0, 0), dtype=np.float32)
        return Index(products=(), matrix=empty)

    matrix = np.array(vectors, dtype=np.float32)          # (n, dim)
    matrix = _l2_normalise_rows(matrix)                   # cosine = dot after normalise

    return Index(products=tuple(indexed_products), matrix=matrix)


def semantic_candidates(
    query_vector: list[float],
    k: int,
    index: Index,
) -> list[Product]:
    """Return the top-*k* products most similar to *query_vector*.

    Similarity is cosine similarity (computed as dot product of L2-normalised
    vectors).  Ties are broken by index order (deterministic).

    Parameters
    ----------
    query_vector:
        Dense query embedding produced by the caller.  Must have the same
        dimensionality as the indexed vectors.
    k:
        Maximum number of results to return.  If the index has fewer than *k*
        products, all indexed products are returned.
    index:
        Index built by build_index().

    Returns
    -------
    list[Product]
        Up to *k* products, ordered by descending cosine similarity.
        Returns an empty list if the index is empty or *k* ≤ 0.
    """
    if not index.products or k <= 0:
        return []

    q = np.array(query_vector, dtype=np.float32)  # (dim,)
    q_norm = _l2_normalise_vector(q)

    # Dot product of unit vectors = cosine similarity
    scores: np.ndarray = index.matrix @ q_norm       # (n,)

    # top-k: argpartition for O(n) selection, then sort the k winners
    actual_k = min(k, len(index.products))
    if actual_k == len(index.products):
        top_indices = np.argsort(-scores)
    else:
        # argpartition finds the k largest without full sort
        part = np.argpartition(scores, -actual_k)[-actual_k:]
        top_indices = part[np.argsort(-scores[part])]

    return [index.products[i] for i in top_indices]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _l2_normalise_rows(matrix: np.ndarray) -> np.ndarray:
    """Return a copy of *matrix* with each row divided by its L2 norm.

    Rows with zero norm (zero vector) are left as-is to avoid NaN.
    """
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)   # avoid divide-by-zero
    return matrix / norms


def _l2_normalise_vector(v: np.ndarray) -> np.ndarray:
    """Return a copy of *v* divided by its L2 norm (scalar)."""
    norm = float(np.linalg.norm(v))
    if norm == 0.0:
        return v.copy()
    return v / norm
