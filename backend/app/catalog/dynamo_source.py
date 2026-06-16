"""app.catalog.dynamo_source — load catalog + embeddings from DynamoDB at startup.

Responsibility : scan the Products DynamoDB table once at startup and return
                 the same (list[Product], dict[str, list[float]]) types that
                 the JSON loaders return.  The rest of the application —
                 engine, semantic index, API — is completely unaware of the
                 source.

MUST NOT       : be called per-request. This is a startup loader only.
                 Per-query retrieval ALWAYS uses the in-memory index (INV-05).
                 Must not import app.ai or app.engine (INV-01).

Activation:
    Set CATALOG_SOURCE=dynamo in the environment (or .env).
    Leave unset (or CATALOG_SOURCE=json) to use the JSON hot path (default).

DynamoDB schema:
    Table: Products (name from env DYNAMO_PRODUCTS_TABLE, default "products")
      PK   = product_id          (String)
      GSI1 PK = category         (String)
      GSI1 SK = subcategory#product_id (String)
      Embedding inline attribute = embedding (List of Numbers)
      All other Product fields stored as a JSON string in "data" attribute.

    Table: Sessions (name from env DYNAMO_SESSIONS_TABLE, default "sessions")
      PK   = session_id          (String)
      — session storage is additive and not used by this loader —

AWS credentials / region picked up from the standard boto3 chain:
    AWS_REGION (or AWS_DEFAULT_REGION), AWS_ACCESS_KEY_ID, etc.
"""

from __future__ import annotations

import json
import os
from decimal import Decimal
from typing import Any

from app.contracts import Product


_DEFAULT_PRODUCTS_TABLE = "products"
_DEFAULT_SESSIONS_TABLE = "sessions"


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _deserialise_product(item: dict[str, Any]) -> Product:
    """Convert a raw DynamoDB item dict into a validated Product.

    The "data" attribute stores all non-key fields as a JSON string.
    The "embedding" attribute stores the vector as a DynamoDB List of Numbers.
    """
    raw: dict[str, Any] = json.loads(item["data"])
    # product_id is the PK — ensure it matches the stored id field
    raw.setdefault("id", item["product_id"])
    return Product.model_validate(raw)


def _deserialise_embedding(item: dict[str, Any]) -> list[float] | None:
    """Extract the embedding vector from a DynamoDB item if present."""
    if "embedding" not in item:
        return None
    # DynamoDB Number type comes back as Decimal — convert to float
    return [float(v) for v in item["embedding"]]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def load_from_dynamo(
    table_name: str | None = None,
    region: str | None = None,
    endpoint_url: str | None = None,
) -> tuple[list[Product], dict[str, list[float]]]:
    """Scan the Products table and return (products, embeddings).

    Parameters
    ----------
    table_name:
        Override the DynamoDB table name (default: DYNAMO_PRODUCTS_TABLE env
        var, or "products").
    region:
        Override the AWS region (default: AWS_REGION or AWS_DEFAULT_REGION).
    endpoint_url:
        Override the DynamoDB endpoint URL.  Used for local testing with
        DynamoDB Local or moto.

    Returns
    -------
    (list[Product], dict[str, list[float]])
        The same types returned by load_catalog() + load_embeddings() so
        the rest of the application needs no changes.
    """
    try:
        import boto3  # noqa: PLC0415 — intentional late import (INV-01)
    except ImportError as exc:
        raise ImportError(
            "boto3 is required for CATALOG_SOURCE=dynamo. "
            "Run: pip install boto3"
        ) from exc

    _table_name = (
        table_name
        or os.getenv("DYNAMO_PRODUCTS_TABLE", _DEFAULT_PRODUCTS_TABLE)
    )
    _region = (
        region
        or os.getenv("AWS_REGION")
        or os.getenv("AWS_DEFAULT_REGION", "us-east-1")
    )

    kwargs: dict[str, Any] = {"region_name": _region}
    if endpoint_url:
        kwargs["endpoint_url"] = endpoint_url
    elif os.getenv("DYNAMO_ENDPOINT_URL"):
        kwargs["endpoint_url"] = os.getenv("DYNAMO_ENDPOINT_URL")

    dynamodb = boto3.resource("dynamodb", **kwargs)
    table = dynamodb.Table(_table_name)

    products: list[Product] = []
    embeddings: dict[str, list[float]] = {}
    errors: list[str] = []

    # Full table scan — acceptable at startup for 600–2000 items.
    # Uses pagination automatically via boto3's scan paginator.
    paginator = boto3.client("dynamodb", **kwargs).get_paginator("scan")
    pages = paginator.paginate(TableName=_table_name)

    for page in pages:
        for raw_item in page.get("Items", []):
            # boto3 resource returns Python types; client returns DynamoDB types.
            # We used the client paginator so we need to deserialise.
            item = _deserialise_dynamo_types(raw_item)
            try:
                product = _deserialise_product(item)
                products.append(product)
                vec = _deserialise_embedding(item)
                if vec is not None:
                    embeddings[product.id] = vec
            except Exception as exc:  # noqa: BLE001
                pid = item.get("product_id", "<unknown>")
                errors.append(f"{pid}: {exc}")

    if errors:
        import warnings
        warnings.warn(
            f"DynamoDB loader: {len(errors)} items failed to deserialise.\n"
            + "\n".join(errors[:5]),
            stacklevel=2,
        )

    return products, embeddings


def _deserialise_dynamo_types(item: dict[str, Any]) -> dict[str, Any]:
    """Convert DynamoDB typed attribute dict to plain Python types.

    DynamoDB client scan returns items like:
        {"product_id": {"S": "sku_001"}, "data": {"S": "..."}, ...}
    This converts them to:
        {"product_id": "sku_001", "data": "...", ...}
    """
    result: dict[str, Any] = {}
    for key, typed_val in item.items():
        if "S" in typed_val:
            result[key] = typed_val["S"]
        elif "N" in typed_val:
            result[key] = Decimal(typed_val["N"])
        elif "BOOL" in typed_val:
            result[key] = typed_val["BOOL"]
        elif "NULL" in typed_val:
            result[key] = None
        elif "L" in typed_val:
            result[key] = [_deserialise_scalar(v) for v in typed_val["L"]]
        elif "M" in typed_val:
            result[key] = _deserialise_dynamo_types(typed_val["M"])
        else:
            result[key] = typed_val  # pass through unknown types
    return result


def _deserialise_scalar(typed_val: dict[str, Any]) -> Any:
    """Deserialise a single DynamoDB typed value (used for list elements)."""
    if "S" in typed_val:
        return typed_val["S"]
    if "N" in typed_val:
        return float(typed_val["N"])
    if "BOOL" in typed_val:
        return typed_val["BOOL"]
    if "NULL" in typed_val:
        return None
    return typed_val
