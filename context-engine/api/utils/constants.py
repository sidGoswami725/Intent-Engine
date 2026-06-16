"""
api/utils/constants.py

Application-wide constants.

Keep values that appear in more than one module here to prevent
magic strings / numbers from spreading across the codebase.
"""

import os
from pathlib import Path

# ── Filesystem ─────────────────────────────────────────────────────────────────

# Absolute path to the api/ package root
API_ROOT: Path = Path(__file__).parent.parent.resolve()

# Absolute path to the prompts/ directory
PROMPTS_DIR: Path = API_ROOT / "prompts"


# ── Prompt file names ──────────────────────────────────────────────────────────

SYSTEM_PROMPT_FILE = "system_prompt.txt"
BROWSER_PROMPT_FILE = "browser_prompt.txt"
CALENDAR_PROMPT_FILE = "calendar_prompt.txt"


# ── Intent extraction ──────────────────────────────────────────────────────────

# Minimum confidence below which we override intent → "unknown"
MIN_CONFIDENCE_THRESHOLD: float = 0.30

# JSON keys expected in every model response
REQUIRED_RESPONSE_KEYS = {
    "source",
    "intent",
    "entities",
    "event_type",
    "people_count",
    "confidence",
}

# Intent and event_type are now free-form strings chosen by the LLM.
# No fixed validation set — the LLM picks the most accurate label.

# Valid source literals (mirrors ContextSource enum)
VALID_SOURCES = {
    "browser",
    "calendar",
    "gmail",
    "screenshot",
    "purchase_history",
    "smart_home",
}
