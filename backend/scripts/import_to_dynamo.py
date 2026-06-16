"""scripts/import_to_dynamo.py — import catalog + embeddings into DynamoDB.

Run from the project root:
    python scripts/import_to_dynamo.py [--table TABLE] [--sessions-table TABLE]
                                        [--endpoint URL] [--batch N]

Reads:
    app/catalog/catalog.json        — 630 products
    app/catalog/embeddings.json     — 630 embedding vectors (optional)

Writes to DynamoDB Products table:
    PK   = product_id          (String)
    GSI1 PK = category         (String)
    GSI1 SK = subcategory#product_id (String)
    data     = full product JSON  (String)
    embedding = vector            (List of Numbers, if available)

Creates the Sessions table (PK = session_id) if it doesn't exist.

The script is idempotent: running it twice with the same catalog produces the
same items (PutItem overwrites on matching PK).

Prerequisites:
    pip install boto3
    AWS credentials in environment or ~/.aws/credentials
    DynamoDB tables must exist (or use --create-tables flag)

Local testing:
    docker run -p 8000:8000 amazon/dynamodb-local
    python scripts/import_to_dynamo.py --endpoint http://localhost:8000 --create-tables
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

_ROOT = Path(__file__).parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

_CATALOG_PATH   = _ROOT / "app" / "catalog" / "catalog.json"
_EMBEDDINGS_PATH = _ROOT / "app" / "catalog" / "embeddings.json"

_PRODUCTS_TABLE  = os.getenv("DYNAMO_PRODUCTS_TABLE",  "products")
_SESSIONS_TABLE  = os.getenv("DYNAMO_SESSIONS_TABLE",  "sessions")


# ---------------------------------------------------------------------------
# Table creation helpers
# ---------------------------------------------------------------------------

def _create_products_table(client, table_name: str) -> None:
    """Create the Products table with GSI1 (category / subcategory#product_id)."""
    try:
        client.create_table(
            TableName=table_name,
            KeySchema=[{"AttributeName": "product_id", "KeyType": "HASH"}],
            AttributeDefinitions=[
                {"AttributeName": "product_id",       "AttributeType": "S"},
                {"AttributeName": "category",          "AttributeType": "S"},
                {"AttributeName": "subcategory_pk",    "AttributeType": "S"},
            ],
            GlobalSecondaryIndexes=[{
                "IndexName": "GSI1-category-subcategory",
                "KeySchema": [
                    {"AttributeName": "category",       "KeyType": "HASH"},
                    {"AttributeName": "subcategory_pk", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            }],
            BillingMode="PAY_PER_REQUEST",
        )
        print(f"  Created table: {table_name}")
    except client.exceptions.ResourceInUseException:
        print(f"  Table already exists: {table_name}")


def _create_sessions_table(client, table_name: str) -> None:
    """Create the Sessions table (PK = session_id)."""
    try:
        client.create_table(
            TableName=table_name,
            KeySchema=[{"AttributeName": "session_id", "KeyType": "HASH"}],
            AttributeDefinitions=[
                {"AttributeName": "session_id", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        print(f"  Created table: {table_name}")
    except client.exceptions.ResourceInUseException:
        print(f"  Table already exists: {table_name}")


def _wait_for_table(client, table_name: str, max_wait_s: int = 60) -> None:
    """Wait until the table status is ACTIVE (for local Dynamo / on-demand)."""
    deadline = time.time() + max_wait_s
    while time.time() < deadline:
        resp = client.describe_table(TableName=table_name)
        if resp["Table"]["TableStatus"] == "ACTIVE":
            return
        time.sleep(1)
    raise TimeoutError(f"Table {table_name!r} did not become ACTIVE in {max_wait_s}s")


# ---------------------------------------------------------------------------
# Import helpers
# ---------------------------------------------------------------------------

def _product_to_item(product: dict, embedding: list[float] | None) -> dict:
    """Convert a catalog product dict to a DynamoDB item dict."""
    product_id = product["id"]
    item: dict = {
        "product_id":    product_id,
        "category":      product.get("category", ""),
        "subcategory_pk": f"{product.get('subcategory', '')}#{product_id}",
        "data":          json.dumps(product, ensure_ascii=False),
    }
    if embedding is not None:
        # DynamoDB NumberSet / List — store as Decimal for boto3 serialisation
        item["embedding"] = [Decimal(str(v)) for v in embedding]
    return item


def import_products(
    table_name: str,
    client,
    resource,
    batch_size: int = 25,
    verbose: bool = True,
) -> int:
    """Import all products + embeddings into DynamoDB. Returns count written."""
    products: list[dict] = json.loads(_CATALOG_PATH.read_text(encoding="utf-8"))
    embeddings: dict[str, list[float]] = {}
    if _EMBEDDINGS_PATH.exists():
        embeddings = json.loads(_EMBEDDINGS_PATH.read_text(encoding="utf-8"))
        if verbose:
            print(f"  Embeddings loaded: {len(embeddings)}")
    else:
        if verbose:
            print("  embeddings.json not found — importing without vectors")

    table = resource.Table(table_name)
    written = 0
    t0 = time.perf_counter()

    # DynamoDB batch_writer handles retries and chunking automatically
    with table.batch_writer() as batch:
        for i, product in enumerate(products, 1):
            vec = embeddings.get(product["id"])
            item = _product_to_item(product, vec)
            batch.put_item(Item=item)
            written += 1
            if verbose and i % batch_size == 0:
                elapsed = time.perf_counter() - t0
                rate = i / elapsed
                remaining = (len(products) - i) / rate if rate > 0 else 0
                print(f"  [{i:>5}/{len(products)}] written  "
                      f"({rate:.1f}/s, ~{remaining:.0f}s remaining)")

    elapsed_total = time.perf_counter() - t0
    if verbose:
        print(f"\n  Done. Wrote {written} items in {elapsed_total:.1f}s")
    return written


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Import catalog to DynamoDB")
    parser.add_argument("--table", default=_PRODUCTS_TABLE,
                        help=f"Products table name (default: {_PRODUCTS_TABLE})")
    parser.add_argument("--sessions-table", default=_SESSIONS_TABLE,
                        help=f"Sessions table name (default: {_SESSIONS_TABLE})")
    parser.add_argument("--endpoint", default=None,
                        help="DynamoDB endpoint URL (for local testing)")
    parser.add_argument("--create-tables", action="store_true",
                        help="Create tables if they do not exist")
    parser.add_argument("--batch", type=int, default=25,
                        help="Progress log interval (default: 25)")
    args = parser.parse_args()

    import boto3

    region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION", "us-east-1")
    kwargs: dict = {"region_name": region}
    if args.endpoint:
        kwargs["endpoint_url"] = args.endpoint

    client   = boto3.client("dynamodb", **kwargs)
    resource = boto3.resource("dynamodb", **kwargs)

    print(f"\n  Products table : {args.table}")
    print(f"  Sessions table : {args.sessions_table}")
    print(f"  Endpoint       : {args.endpoint or 'AWS default'}")
    print(f"  Region         : {region}")
    print()

    if args.create_tables:
        _create_products_table(client, args.table)
        _create_sessions_table(client, args.sessions_table)
        _wait_for_table(client, args.table)
        _wait_for_table(client, args.sessions_table)
        print()

    count = import_products(
        table_name=args.table,
        client=client,
        resource=resource,
        batch_size=args.batch,
    )
    print(f"\n  Import complete: {count} products written to '{args.table}'")
