"""app.engine.catalog_index — precomputed bucketed index over the catalog.

Responsibility : build, once at startup, a read-only index that maps
                 category and (category, subcategory) to the products that
                 belong to them so that per-slot retrieval scopes to a small
                 bucket instead of scanning the whole catalog.

MUST NOT       : import app.ai, anthropic, openai, google.generativeai, httpx,
                 requests, aiohttp, or any HTTP / model-client library (INV-01).
                 The index is built from catalog data only and is never mutated
                 at runtime (INV-05).

Why this exists (scalability)
-----------------------------
``candidates_for_slot`` previously scanned every product in the catalog for
every slot and produced a RejectionRecord for each non-matching row.  With an
N-product catalog and M slots that is O(N·M) comparisons and O(N·M) record
allocations — the dominant cost as the catalog grows.

This index turns the category / subcategory match (the two cheapest but most
frequently-failing filters) into an O(1) dictionary lookup.  Each slot then
only evaluates the genuinely in-scope products against the remaining hard
filters (dietary, compatibility, availability).  Bucket sizes are bounded by
how many products share a subcategory — independent of total catalog size.

Determinism (INV-06)
--------------------
Buckets preserve catalog insertion order, so iterating a bucket yields the same
order on every call.  Building the index from the same catalog always produces
identical buckets.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from app.contracts import Product


@dataclass(frozen=True)
class CatalogIndex:
    """Immutable bucketed view of the catalog.

    Attributes
    ----------
    by_category:
        category -> products in that category (catalog order).
    by_cat_subcat:
        (category, subcategory) -> products in that exact bucket (catalog order).
    size:
        Total number of indexed products (== len(catalog)).
    """

    by_category: dict[str, tuple[Product, ...]]
    by_cat_subcat: dict[tuple[str, str], tuple[Product, ...]]
    size: int

    def pool_for(self, category: str, subcategory: str) -> tuple[Product, ...]:
        """Return the candidate pool for an (category, subcategory) lookup.

        An empty *subcategory* means "any subcategory within the category"
        (used by the single_item template, which leaves subcategory blank so
        that compatibility drives selection) — in that case the whole-category
        bucket is returned.

        Returns an empty tuple when nothing matches.
        """
        if subcategory == "":
            return self.by_category.get(category, ())
        return self.by_cat_subcat.get((category, subcategory), ())


def build_catalog_index(catalog: list[Product]) -> CatalogIndex:
    """Build an immutable :class:`CatalogIndex` from *catalog*.

    Pure and deterministic: same catalog → identical index.  Called once at
    startup; the result is shared across requests without locks because it is
    frozen and the underlying tuples are immutable.
    """
    by_category: dict[str, list[Product]] = defaultdict(list)
    by_cat_subcat: dict[tuple[str, str], list[Product]] = defaultdict(list)

    for product in catalog:
        by_category[product.category].append(product)
        by_cat_subcat[(product.category, product.subcategory)].append(product)

    # Freeze the lists into tuples so the index cannot be mutated at runtime.
    return CatalogIndex(
        by_category={k: tuple(v) for k, v in by_category.items()},
        by_cat_subcat={k: tuple(v) for k, v in by_cat_subcat.items()},
        size=len(catalog),
    )
