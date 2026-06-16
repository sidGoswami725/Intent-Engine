"""
api/schemas/enums.py

All enumeration types used across the Context Engine.
"""

from enum import Enum


class ContextSource(str, Enum):
    """Identifies which system produced the raw context."""
    BROWSER = "browser"
    CALENDAR = "calendar"
    # Future sources — add here without touching any other schema
    GMAIL = "gmail"
    SCREENSHOT = "screenshot"
    PURCHASE_HISTORY = "purchase_history"
    SMART_HOME = "smart_home"


class ShoppingIntent(str, Enum):
    """High-level shopping intent categories."""
    RECIPE = "recipe"
    PARTY = "party"
    TRAVEL = "travel"
    GROCERIES = "groceries"
    FITNESS = "fitness"
    ENTERTAINMENT = "entertainment"
    UNKNOWN = "unknown"


class EventType(str, Enum):
    """Granular event sub-types (calendar & social)."""
    BIRTHDAY = "birthday"
    HOUSE_PARTY = "house_party"
    TREK = "trek"
    MOVIE_NIGHT = "movie_night"
    WEDDING = "wedding"
    OFFICE_PARTY = "office_party"
    OTHER = "other"
