"""app.adapters — intent input adapters: Typed, Page (Invisible Storefront), Ambient.

Responsibility : normalise every intent source (typed text, page HTML/URL, ambient event)
                 into a canonical IntentSpec; thin layer only.
MUST NOT       : contain engine logic, scoring, or direct LLM calls (delegate to app.ai).
                 Raw text, HTML, or event payloads MUST NOT pass directly into app.engine.
"""
