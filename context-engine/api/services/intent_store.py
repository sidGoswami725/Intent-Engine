"""
api/services/intent_store.py

Thread-safe, in-memory store for the most recent intent extractions.
The frontend polls GET /intent/latest to pick up new context signals.
"""

import threading
import time
from typing import Optional

from api.schemas.response import IntentResponse

_MAX_INTENTS = 20

_lock = threading.Lock()
_intents: list[dict] = []
_counter: int = 0


def push(intent: IntentResponse) -> int:
    global _counter
    with _lock:
        _counter += 1
        entry = {
            "id": _counter,
            "timestamp": time.time(),
            "intent": intent.model_dump(),
        }
        _intents.append(entry)
        if len(_intents) > _MAX_INTENTS:
            _intents.pop(0)
        return _counter


def get_latest(since_id: int = 0) -> list[dict]:
    with _lock:
        return [e for e in _intents if e["id"] > since_id]


def get_most_recent() -> Optional[dict]:
    with _lock:
        return _intents[-1] if _intents else None
