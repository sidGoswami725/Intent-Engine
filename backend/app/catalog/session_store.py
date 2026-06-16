"""app.catalog.session_store — persist Bundle + IntentSpec to DynamoDB Sessions.

Responsibility : write a completed request (intent_spec + bundle) to the Sessions
                 table so bundles can be retrieved by session_id / bundle_id later.
                 Falls back silently when DynamoDB is unavailable so the request
                 path is never blocked by session storage.

MUST NOT       : be called on the critical hot path in a blocking way.
                 Write is best-effort (fire-and-forget in a thread) — INV-10.
                 Must not import app.engine or app.ai providers (INV-01).

Schema (Sessions table):
    PK   = session_id     (String) — bundle_id used as session key
    TTL  = ttl            (Number) — epoch seconds; items auto-expire after 24h
    data = JSON string    — full IntentResponse payload

Activation:
    SESSION_STORE=dynamo   — write sessions to DynamoDB (default when
                             CATALOG_SOURCE=dynamo)
    SESSION_STORE=none     — disable session writes (default otherwise)
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.contracts.models import Bundle, IntentSpec

_DEFAULT_SESSIONS_TABLE = "sessions"
_TTL_SECONDS = 86400   # 24 hours


def _resolve_sessions_table() -> str:
    return (
        os.getenv("DYNAMODB_SESSIONS_TABLE")
        or os.getenv("DYNAMO_SESSIONS_TABLE")
        or _DEFAULT_SESSIONS_TABLE
    )


def _is_enabled() -> bool:
    """Return True when session writes are active.

    Defaults to enabled when CATALOG_SOURCE=dynamo, disabled otherwise.
    Override explicitly with SESSION_STORE=dynamo|none.
    """
    explicit = os.getenv("SESSION_STORE", "").lower()
    if explicit == "none":
        return False
    if explicit == "dynamo":
        return True
    # Implicit: follow CATALOG_SOURCE
    return os.getenv("CATALOG_SOURCE", "json").lower() == "dynamo"


def _write(payload: dict[str, Any], table_name: str, region: str) -> None:
    """Write *payload* to the Sessions table. Called in a background thread."""
    try:
        import boto3  # noqa: PLC0415

        kwargs: dict[str, Any] = {"region_name": region}
        endpoint = os.getenv("DYNAMO_ENDPOINT_URL") or os.getenv("DYNAMODB_ENDPOINT_URL")
        if endpoint:
            kwargs["endpoint_url"] = endpoint

        table = boto3.resource("dynamodb", **kwargs).Table(table_name)
        table.put_item(Item=payload)
    except Exception:  # noqa: BLE001
        # Session write failure must never surface to the caller (INV-10).
        pass


def save_session(spec: "IntentSpec", bundle: "Bundle", _sync: bool = False) -> None:
    """Persist *spec* + *bundle* to DynamoDB in a background thread.

    The write is fire-and-forget so it does not block the HTTP response.
    No exception is ever raised to the caller.

    Parameters
    ----------
    _sync:
        When True the write happens in the calling thread (used in tests to
        keep the write inside the moto mock context).  Never set this in
        production code.
    """
    if not _is_enabled():
        return

    table_name = _resolve_sessions_table()
    region = (
        os.getenv("AWS_REGION")
        or os.getenv("AWS_DEFAULT_REGION", "us-east-1")
    )

    # Serialise to plain dicts — avoids Decimal issues with Pydantic models.
    try:
        payload: dict[str, Any] = {
            "session_id": bundle.bundle_id,
            "intent_id": bundle.intent_id,
            "ttl": int(time.time()) + _TTL_SECONDS,
            "source": spec.source,
            "raw_input": spec.raw_input,
            "goal_type": spec.goal_type,
            "category": spec.category,
            "data": json.dumps(
                {
                    "intent_spec": spec.model_dump(),
                    "bundle": bundle.model_dump(),
                },
                ensure_ascii=False,
                default=str,   # handles any residual non-serialisable types
            ),
        }
    except Exception:  # noqa: BLE001
        return

    if _sync:
        _write(payload, table_name, region)
        return

    thread = threading.Thread(
        target=_write,
        args=(payload, table_name, region),
        daemon=True,   # don't block shutdown
    )
    thread.start()


def get_session(bundle_id: str) -> dict[str, Any] | None:
    """Retrieve a previously saved session by *bundle_id*.

    Returns the deserialized ``data`` dict, or None if not found / unavailable.
    """
    if not _is_enabled():
        return None

    table_name = _resolve_sessions_table()
    region = (
        os.getenv("AWS_REGION")
        or os.getenv("AWS_DEFAULT_REGION", "us-east-1")
    )

    try:
        import boto3  # noqa: PLC0415

        kwargs: dict[str, Any] = {"region_name": region}
        endpoint = os.getenv("DYNAMO_ENDPOINT_URL") or os.getenv("DYNAMODB_ENDPOINT_URL")
        if endpoint:
            kwargs["endpoint_url"] = endpoint

        table = boto3.resource("dynamodb", **kwargs).Table(table_name)
        resp = table.get_item(Key={"session_id": bundle_id})
        item = resp.get("Item")
        if not item:
            return None
        return json.loads(item["data"])
    except Exception:  # noqa: BLE001
        return None
