"""app.catalog — catalog.json / templates.json loader; read-only in-memory store.

Responsibility : load and expose the product catalog and bundle templates at startup.
MUST NOT       : mutate catalog data at runtime, make LLM calls, or import app.ai / app.engine.
"""
