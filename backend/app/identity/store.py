"""app.identity.store — UserStore + OrderStore with JSON (default) and DynamoDB backends.

Responsibility : persist and retrieve Users and Orders.
                 Backend is selected by env var IDENTITY_SOURCE (default: "json").

MUST NOT       : import app.engine, app.ai, or any scoring/retrieval logic.
                 No profile derivation here — raw data access only.

Backends
--------
json   (default)
    Reads app/identity/seed_users.json and seed_orders.json at startup.
    Suitable for local dev and the hackathon demo.
    Runtime upserts are stored in an in-memory dict — changes do NOT persist
    across restarts for the json backend.

dynamo
    Reads/writes DynamoDB tables whose names are set by:
        DYNAMODB_USERS_TABLE  (default: "users")
        DYNAMODB_ORDERS_TABLE (default: "orders")

    Actual DynamoDB schema (confirmed by inspection):
        Users:  PK = user_id (HASH)
                Attributes: email, display_name, explicit_prefs (JSON string or missing)

        Orders: PK = user_id (HASH), SK = sort_key (RANGE)
                sort_key format: "timestamp#order_id"
                items: stored as a JSON string (not a list)
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from app.contracts.models import Order, OrderItem, User

_IDENTITY_DIR = Path(__file__).parent
_USERS_PATH   = _IDENTITY_DIR / "seed_users.json"
_ORDERS_PATH  = _IDENTITY_DIR / "seed_orders.json"


# ---------------------------------------------------------------------------
# JSON backend — in-memory dicts (initialised from seed files at import time)
# ---------------------------------------------------------------------------

def _build_users_dict() -> dict[str, User]:
    raw: list[dict] = json.loads(_USERS_PATH.read_text(encoding="utf-8"))
    return {u["user_id"]: User.model_validate(u) for u in raw}


def _build_orders_dict() -> dict[str, list[Order]]:
    raw: list[dict] = json.loads(_ORDERS_PATH.read_text(encoding="utf-8"))
    result: dict[str, list[Order]] = {}
    for o in raw:
        uid = o["user_id"]
        result.setdefault(uid, []).append(Order.model_validate(o))
    return result


# Module-level mutable stores (initialised once, survive for process lifetime)
_JSON_USERS: dict[str, User] = _build_users_dict()
_JSON_ORDERS: dict[str, list[Order]] = _build_orders_dict()


# ---------------------------------------------------------------------------
# DynamoDB helpers
# ---------------------------------------------------------------------------

def _dynamo_resource():
    import boto3  # noqa: PLC0415
    region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION", "us-east-1")
    endpoint = os.getenv("DYNAMO_ENDPOINT_URL") or None
    kwargs: dict[str, Any] = {"region_name": region}
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    return boto3.resource("dynamodb", **kwargs)


def _get_user_from_dynamo(user_id: str) -> User | None:
    resource = _dynamo_resource()
    table_name = os.getenv("DYNAMODB_USERS_TABLE", "users")
    table = resource.Table(table_name)
    resp = table.get_item(Key={"user_id": user_id})
    item = resp.get("Item")
    if not item:
        return None
    return _parse_user_item(item)


def _list_users_from_dynamo() -> list[User]:
    resource = _dynamo_resource()
    table_name = os.getenv("DYNAMODB_USERS_TABLE", "users")
    table = resource.Table(table_name)
    resp = table.scan()
    return [_parse_user_item(item) for item in resp.get("Items", [])]


def _parse_user_item(item: dict) -> User:
    """Parse a DynamoDB user item, handling explicit_prefs as JSON string or None."""
    prefs = item.get("explicit_prefs")
    if isinstance(prefs, str):
        try:
            prefs = json.loads(prefs) if prefs and prefs != "None" else None
        except (json.JSONDecodeError, TypeError):
            prefs = None
    return User(
        user_id=item["user_id"],
        email=item.get("email", ""),
        display_name=item.get("display_name", item["user_id"]),
        explicit_prefs=prefs,
    )


def _upsert_user_to_dynamo(user: User) -> None:
    resource = _dynamo_resource()
    table_name = os.getenv("DYNAMODB_USERS_TABLE", "users")
    table = resource.Table(table_name)
    item: dict[str, Any] = {
        "user_id": user.user_id,
        "email": user.email,
        "display_name": user.display_name,
    }
    # Serialize explicit_prefs as JSON string to match existing table format
    if user.explicit_prefs is not None:
        item["explicit_prefs"] = json.dumps(user.explicit_prefs)
    table.put_item(Item=item)


def _get_user_by_email_from_dynamo(email: str) -> User | None:
    """Scan DynamoDB users table for a matching email (case-insensitive)."""
    from boto3.dynamodb.conditions import Attr  # noqa: PLC0415
    resource = _dynamo_resource()
    table_name = os.getenv("DYNAMODB_USERS_TABLE", "users")
    table = resource.Table(table_name)
    # Try exact match first
    resp = table.scan(FilterExpression=Attr("email").eq(email.lower()))
    items = resp.get("Items", [])
    if items:
        return _parse_user_item(items[0])
    # Fall back to case-insensitive Python scan
    resp2 = table.scan()
    for item in resp2.get("Items", []):
        if item.get("email", "").lower() == email.lower():
            return _parse_user_item(item)
    return None


def _write_order_to_dynamo(order: Order) -> None:
    """Write a single Order to DynamoDB orders table.

    Schema: PK=user_id, SK=sort_key (format: timestamp#order_id)
    items stored as JSON string to match existing table format.
    """
    resource = _dynamo_resource()
    table_name = os.getenv("DYNAMODB_ORDERS_TABLE", "orders")
    table = resource.Table(table_name)
    sort_key = f"{order.timestamp}#{order.order_id}"
    table.put_item(Item={
        "user_id": order.user_id,
        "sort_key": sort_key,
        "order_id": order.order_id,
        "timestamp": order.timestamp,
        # Store items as JSON string — matches the existing table format
        "items": json.dumps([item.model_dump() for item in order.items]),
    })


def _get_order_history_from_dynamo(user_id: str) -> list[Order]:
    resource = _dynamo_resource()
    table_name = os.getenv("DYNAMODB_ORDERS_TABLE", "orders")
    table = resource.Table(table_name)
    from boto3.dynamodb.conditions import Key  # noqa: PLC0415
    resp = table.query(KeyConditionExpression=Key("user_id").eq(user_id))
    orders = []
    for item in resp.get("Items", []):
        # items is stored as a JSON string in DynamoDB
        raw_items = item.get("items", [])
        if isinstance(raw_items, str):
            try:
                raw_items = json.loads(raw_items)
            except (json.JSONDecodeError, TypeError):
                raw_items = []
        order_items = [OrderItem.model_validate(i) for i in raw_items]
        orders.append(Order(
            order_id=item["order_id"],
            user_id=item["user_id"],
            timestamp=item["timestamp"],
            items=order_items,
        ))
    return orders


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def _source() -> str:
    return os.getenv("IDENTITY_SOURCE", "json").lower()


class UserStore:

    @staticmethod
    def get_user(user_id: str) -> User | None:
        if _source() == "dynamo":
            return _get_user_from_dynamo(user_id)
        return _JSON_USERS.get(user_id)

    @staticmethod
    def get_user_by_email(email: str) -> User | None:
        if _source() == "dynamo":
            return _get_user_by_email_from_dynamo(email)
        email_lower = email.lower()
        for user in _JSON_USERS.values():
            if user.email.lower() == email_lower:
                return user
        return None

    @staticmethod
    def list_users() -> list[User]:
        if _source() == "dynamo":
            return _list_users_from_dynamo()
        return list(_JSON_USERS.values())

    @staticmethod
    def upsert_user(user: User) -> None:
        if _source() == "dynamo":
            _upsert_user_to_dynamo(user)
        else:
            _JSON_USERS[user.user_id] = user


class OrderStore:

    @staticmethod
    def add_order(order: Order) -> None:
        """Write a new confirmed order to the store."""
        if _source() == "dynamo":
            _write_order_to_dynamo(order)
        else:
            _JSON_ORDERS.setdefault(order.user_id, []).append(order)

    @staticmethod
    def get_order_history(user_id: str) -> list[Order]:
        """Return all orders for *user_id*, newest-first. Empty list if none."""
        if _source() == "dynamo":
            orders = _get_order_history_from_dynamo(user_id)
        else:
            orders = list(_JSON_ORDERS.get(user_id, []))
        return sorted(orders, key=lambda o: o.timestamp, reverse=True)
