"""tests/conftest.py — shared pytest configuration and autouse fixtures."""

import pytest
from app.catalog.loader import load_templates


@pytest.fixture(autouse=True)
def clear_template_cache():
    """Clear the lru_cache on load_templates before each test so template
    changes in templates.json are picked up in the same test session."""
    load_templates.cache_clear()
    yield
