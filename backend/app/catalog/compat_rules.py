"""app.catalog.compat_rules — load device→compatibility requirement rules.

Responsibility : read compat_rules.json once at startup and expose a
                 deterministic lookup dict { device_pattern: {connector, min_wattage} }.

MUST NOT       : make LLM calls, import app.ai, or mutate rules at runtime.
                 Rules are static data — any change requires an explicit data update.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

_RULES_PATH = Path(__file__).parent / "compat_rules.json"


@lru_cache(maxsize=1)
def load_compat_rules() -> dict[str, dict]:
    """Return the device compatibility rules map.

    Keys are lowercase device name patterns (partial-match strings).
    Values are dicts with keys: connector (str), min_wattage (int).

    Called once; subsequent calls return the cached dict.
    Returns {} if the file is missing (graceful degradation).
    """
    if not _RULES_PATH.exists():
        return {}
    raw: dict = json.loads(_RULES_PATH.read_text(encoding="utf-8"))
    # Strip the _comment key if present
    return {k: v for k, v in raw.items() if not k.startswith("_")}
