"""scripts/build_embeddings.py — precompute product embeddings offline.

Run from the project root:
    python scripts/build_embeddings.py [--provider bedrock|fake] [--batch N]

Writes:
    app/catalog/embeddings.json  — mapping { product_id: [float, ...] }

Design principles
-----------------
- PRECOMPUTE ONLY.  This script must never be imported at request time.
  The engine reads embeddings from the pre-built JSON file via
  app.catalog.embeddings_loader.load_embeddings().

- IDEMPOTENT & RESUMABLE.  On every run it:
    1. Loads the existing embeddings.json (if present).
    2. Skips products whose id is already in the map.
    3. Embeds only new/missing products.
    4. Writes the updated map back atomically.

  Interrupted runs can be safely retried — no duplicate API calls for
  already-embedded products.

- DETERMINISTIC INPUT STRING.  For each product the embedding input is:
    "{title}. {description}. subcategory: {subcategory}. tags: {tags_csv}."
  This is the same string the semantic retrieval layer will use at query
  time (for the query side, the same format is applied to the search query).

- GATEWAY-AGNOSTIC.  Defaults to LLM_PROVIDER=bedrock.  Pass --provider fake
  for local testing (writes a deterministic stub vector per product).

Usage examples
--------------
    # Full run against Bedrock (requires AWS creds)
    LLM_PROVIDER=bedrock python scripts/build_embeddings.py

    # Dry-run with FakeGateway (offline, for CI / testing)
    python scripts/build_embeddings.py --provider fake

    # Resume after interruption — only embeds products not yet in the file
    python scripts/build_embeddings.py --provider bedrock
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

_EMBEDDINGS_PATH = _ROOT / "app" / "catalog" / "embeddings.json"


# ---------------------------------------------------------------------------
# Embedding input string builder
# ---------------------------------------------------------------------------

def build_embedding_input(product_dict: dict) -> str:
    """Construct a rich text string for embedding from a product dict.

    Format (same must be used for query-side embedding at retrieval time):
        "{title}. {description}. category: {category}. subcategory: {subcategory}.
         tags: {tags_csv}. [dietary: {dietary_csv}.] [attributes: {attrs_csv}.]"

    Fields included (in order of semantic importance):
      1. title       — primary product identity
      2. description — natural-language purpose and use-case (most valuable)
      3. category    — top-level domain ("grocery", "electronics", …)
      4. subcategory — specific type ("pasta", "charger", …)
      5. tags        — keyword signals
      6. dietary     — dietary flags when present (important for dietary queries)
      7. attributes  — key scalar attributes (weight, capacity, wattage, …)

    Uses dict access so it works on both raw JSON dicts (during build) and
    validated Product objects converted via model_dump().
    """
    title       = product_dict.get("title", "")
    description = product_dict.get("description", "")
    category    = product_dict.get("category", "")
    subcategory = product_dict.get("subcategory", "")
    tags        = product_dict.get("tags", []) or []
    dietary     = product_dict.get("dietary_flags", []) or []
    attributes  = product_dict.get("attributes", {}) or {}

    # ----------------------------------------------------------------
    # Build the parts list in semantic priority order
    # ----------------------------------------------------------------
    parts: list[str] = [title]

    if description:
        parts.append(description)

    if category:
        parts.append(f"category: {category}")

    parts.append(f"subcategory: {subcategory}")

    if tags:
        parts.append(f"tags: {', '.join(str(t) for t in tags)}")

    if dietary:
        parts.append(f"dietary: {', '.join(dietary)}")

    # Include scalar attributes that add semantic signal
    # (skip nulls, dicts, and lists — only include simple values)
    attr_snippets = [
        f"{k}: {v}"
        for k, v in attributes.items()
        if v is not None and not isinstance(v, (dict, list))
    ]
    if attr_snippets:
        parts.append(f"attributes: {', '.join(attr_snippets)}")

    return ". ".join(parts) + "."


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def build_embeddings(
    provider: str = "bedrock",
    batch_size: int = 20,
    embeddings_path: Path = _EMBEDDINGS_PATH,
    catalog_path: Path | None = None,
    verbose: bool = True,
) -> dict[str, list[float]]:
    """Build or update the embeddings map.

    Parameters
    ----------
    provider:
        Gateway provider — "bedrock" or "fake".  Passed to build_gateway().
    batch_size:
        Number of products to embed between progress saves.  If the run is
        interrupted, at most batch_size embeddings are lost.
    embeddings_path:
        Where to read/write the embeddings.json file.
    catalog_path:
        Override catalog file (used in tests to point at a temp file).
    verbose:
        Print progress to stdout.

    Returns
    -------
    dict[str, list[float]]
        The complete embeddings map after the run.
    """
    import os

    # Override env var so build_gateway() picks the right provider
    os.environ["LLM_PROVIDER"] = provider

    from app.ai.gateway import build_gateway
    from app.catalog.loader import load_catalog, load_templates

    # Load catalog — if catalog_path override given, read it raw
    if catalog_path is not None:
        raw_products: list[dict] = json.loads(catalog_path.read_text(encoding="utf-8"))
    else:
        # Use the validated loader but convert back to dicts for uniform handling
        products = load_catalog()
        raw_products = [p.model_dump() for p in products]

    total = len(raw_products)
    if verbose:
        print(f"\n  Catalog loaded: {total} products")

    # Load existing embeddings (resume support)
    existing: dict[str, list[float]] = {}
    if embeddings_path.exists():
        existing = json.loads(embeddings_path.read_text(encoding="utf-8"))
        if verbose:
            print(f"  Existing embeddings: {len(existing)} (will skip these)")

    # Identify products that still need embedding
    pending = [p for p in raw_products if p["id"] not in existing]
    if verbose:
        print(f"  To embed: {len(pending)}")

    if not pending:
        if verbose:
            print("  Nothing to do — all products already embedded.\n")
        return existing

    # Build gateway
    gw = build_gateway(provider=provider)

    # Embed in batches, saving after each batch for resumability
    embeddings = dict(existing)
    t0 = time.perf_counter()
    errors: list[str] = []

    for i, product in enumerate(pending, 1):
        pid = product["id"]
        input_text = build_embedding_input(product)
        try:
            vector = gw.embed(input_text)
            embeddings[pid] = vector
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{pid}: {exc}")
            if verbose:
                print(f"  ERROR embedding {pid}: {exc}")
            continue

        # Progress logging
        if verbose and i % batch_size == 0:
            elapsed = time.perf_counter() - t0
            rate = i / elapsed
            remaining = (len(pending) - i) / rate if rate > 0 else 0
            print(f"  [{i:>5}/{len(pending)}] embedded  "
                  f"({rate:.1f}/s, ~{remaining:.0f}s remaining)")

        # Save after every batch (idempotency / resume)
        if i % batch_size == 0:
            _atomic_write(embeddings_path, embeddings)

    # Final save
    _atomic_write(embeddings_path, embeddings)

    elapsed_total = time.perf_counter() - t0
    if verbose:
        print(f"\n  Done. Embedded {len(pending) - len(errors)} products "
              f"in {elapsed_total:.1f}s")
        if errors:
            print(f"  Errors: {len(errors)}")
        print(f"  Total in file: {len(embeddings)}")
        print(f"  Written to: {embeddings_path}\n")

    return embeddings


def _atomic_write(path: Path, data: dict) -> None:
    """Write JSON atomically via a temp file to avoid corrupt partial writes."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Precompute product embeddings (offline, idempotent)"
    )
    parser.add_argument(
        "--provider", choices=["bedrock", "fake"], default="bedrock",
        help="Embedding provider (default: bedrock)"
    )
    parser.add_argument(
        "--batch", type=int, default=20,
        help="Save interval in products (default: 20)"
    )
    args = parser.parse_args()
    build_embeddings(provider=args.provider, batch_size=args.batch)
