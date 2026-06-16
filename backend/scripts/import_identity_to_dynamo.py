"""scripts/import_identity_to_dynamo.py — seed Users and Orders tables in DynamoDB.

Run from the project root:
    python scripts/import_identity_to_dynamo.py [--endpoint URL] [--create-tables]

Reads:
    app/identity/seed_users.json
    app/identity/seed_orders.json

Writes to DynamoDB:
    Users table  (DYNAMODB_USERS_TABLE env, default "users")
        PK = user_id
    Orders table (DYNAMODB_ORDERS_TABLE env, default "orders")
        PK = user_id
        SK = timestamp#order_id
        Attribute: items (JSON string of order items)

The script is idempotent — PutItem overwrites on matching PK/SK.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

_ROOT = Path(__file__).parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

# Load .env from the backend directory (same pattern as import_to_dynamo.py)
load_dotenv(_ROOT / ".env")

_USERS_PATH  = _ROOT / "app" / "identity" / "seed_users.json"
_ORDERS_PATH = _ROOT / "app" / "identity" / "seed_orders.json"

_DEFAULT_USERS_TABLE  = os.getenv("DYNAMODB_USERS_TABLE",  "users")
_DEFAULT_ORDERS_TABLE = os.getenv("DYNAMODB_ORDERS_TABLE", "orders")


def _boto_kwargs(endpoint: str | None, region: str) -> dict:
    k = {"region_name": region}
    if endpoint:
        k["endpoint_url"] = endpoint
    return k


def _create_users_table(client, table_name: str) -> None:
    try:
        client.create_table(
            TableName=table_name,
            KeySchema=[{"AttributeName": "user_id", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "user_id", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        print(f"  Created table: {table_name}")
    except client.exceptions.ResourceInUseException:
        print(f"  Table already exists: {table_name}")


def _create_orders_table(client, table_name: str) -> None:
    try:
        client.create_table(
            TableName=table_name,
            KeySchema=[
                {"AttributeName": "user_id",  "KeyType": "HASH"},
                {"AttributeName": "sort_key",  "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "user_id",  "AttributeType": "S"},
                {"AttributeName": "sort_key",  "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        print(f"  Created table: {table_name}")
    except client.exceptions.ResourceInUseException:
        print(f"  Table already exists: {table_name}")


def _wait(client, table_name: str) -> None:
    deadline = time.time() + 60
    while time.time() < deadline:
        resp = client.describe_table(TableName=table_name)
        if resp["Table"]["TableStatus"] == "ACTIVE":
            return
        time.sleep(1)
    raise TimeoutError(f"Table {table_name!r} did not become ACTIVE")


def import_users(resource, table_name: str) -> int:
    users = json.loads(_USERS_PATH.read_text(encoding="utf-8"))
    table = resource.Table(table_name)
    with table.batch_writer() as batch:
        for u in users:
            batch.put_item(Item=u)
    print(f"  Imported {len(users)} users → {table_name}")
    return len(users)


def import_orders(resource, table_name: str) -> int:
    orders = json.loads(_ORDERS_PATH.read_text(encoding="utf-8"))
    table = resource.Table(table_name)
    with table.batch_writer() as batch:
        for o in orders:
            item = {
                "user_id":   o["user_id"],
                "sort_key":  f"{o['timestamp']}#{o['order_id']}",
                "order_id":  o["order_id"],
                "timestamp": o["timestamp"],
                "items":     json.dumps(o["items"]),
            }
            batch.put_item(Item=item)
    print(f"  Imported {len(orders)} orders → {table_name}")
    return len(orders)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed identity tables in DynamoDB")
    parser.add_argument("--users-table",  default=_DEFAULT_USERS_TABLE)
    parser.add_argument("--orders-table", default=_DEFAULT_ORDERS_TABLE)
    parser.add_argument("--endpoint",     default=None)
    parser.add_argument("--create-tables", action="store_true")
    args = parser.parse_args()

    import boto3
    region  = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION", "us-east-1")
    kwargs  = _boto_kwargs(args.endpoint, region)
    client   = boto3.client("dynamodb",  **kwargs)
    resource = boto3.resource("dynamodb", **kwargs)

    if args.create_tables:
        _create_users_table(client,  args.users_table)
        _create_orders_table(client, args.orders_table)
        _wait(client, args.users_table)
        _wait(client, args.orders_table)

    import_users(resource,  args.users_table)
    import_orders(resource, args.orders_table)
    print("\n  Done.")
