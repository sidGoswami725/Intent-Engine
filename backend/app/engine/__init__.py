"""app.engine — deterministic decision engine (retrieval, scoring, ranking, bundle assembly).

Responsibility : given an IntentSpec + catalog, produce a DecisionTrace deterministically.
MUST NOT       : import app.ai, anthropic, openai, google.generativeai, httpx, requests,
                 aiohttp, or any HTTP / model-client library (enforced by tests/test_boundaries.py).
"""
