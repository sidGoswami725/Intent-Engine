# Intent-to-Commerce Engine — Invariants

These 10 rules are **non-negotiable** for the lifetime of this project.
Every PR, every file, every stage is checked against them.

---

## INV-01 — Engine is AI-free
`app/engine/` MUST NOT import `app.ai`, `anthropic`, `openai`, `google.generativeai`,
`httpx`, `requests`, `aiohttp`, or any HTTP/model-client library.
The decision engine is deterministic code. It never calls a model.

## INV-02 — LLM never selects a product
The LLM produces an `IntentSpec` (input) and an explanation string (output).
It MUST NOT choose SKUs, prices, quantities, or bundle composition.
All selection is performed by deterministic scoring in `app/engine/`.

## INV-03 — IntentSpec is the only cross-layer contract
Every adapter (`app/adapters/`) MUST emit a valid `IntentSpec`.
The engine MUST accept only `IntentSpec` as its entry point.
No layer may pass raw text, HTML, or event payloads directly into the engine.

## INV-04 — DecisionTrace is the only bridge to the Explainer
The Explainer in `app/ai/` MUST receive only a `DecisionTrace` object.
It MUST NOT receive the raw catalog, the full product list, or the IntentSpec directly.
This guarantees the explanation is grounded and cannot hallucinate SKUs.

## INV-05 — Catalog is read-only at runtime
`app/catalog/` loads `catalog.json` and `templates.json` once at startup.
No runtime code may mutate catalog data.
The catalog is the single source of truth for product attributes and templates.

## INV-06 — Hard filters before soft scores
The engine MUST apply all hard filters (availability, dietary flags, compatibility,
deadline) BEFORE computing soft scores. A product that fails a hard filter MUST
appear in `DecisionTrace.rejected` with its reason. It MUST NOT appear in
`DecisionTrace.selected`.

## INV-07 — Budget constraint is always enforced
`DecisionTrace.totals.price` MUST be ≤ `IntentSpec.constraints.budget_total`
(when a budget is specified). If no budget-feasible bundle exists, the engine
MUST return a best-effort bundle with `budget_exceeded: true` flagged in the trace.
It MUST NOT silently return an over-budget bundle.

## INV-08 — /confirm is a mock; no real payment
`POST /confirm` MUST return a mock order ID and ETA.
It MUST NOT integrate with any real payment, fulfillment, or inventory system.
This is a demo constraint, not a shortcut — state it plainly if asked.

## INV-09 — Ambient signal is always declared as mocked
Any response that originates from the `AmbientAdapter` MUST include
`"signal_mocked": true` in its metadata.
The system MUST NOT imply real calendar, weather, or user-history integration.

## INV-10 — Two LLM calls maximum on the critical path
Each request through `POST /intent` MUST trigger at most two LLM calls:
one for intent/constraint extraction (`IntentExtractor`) and one for explanation
(`Explainer`). Caching of extraction results for canned demo inputs is permitted
and encouraged. Additional LLM calls for logging, analytics, or retries are
permitted out-of-band but MUST NOT block the response.
