# Intent-to-Commerce Engine

> "The intelligence layer that turns any need — typed, detected, or in-context —
> into a purchase-ready decision in seconds. Not a faster shopping session.
> The end of the shopping session."

---

## What it is

A backend pipeline that accepts a need from any input source (typed text, a web
page, or an ambient event signal), normalises it to a canonical `IntentSpec`, and
runs a **deterministic** decision engine that retrieves candidates, scores them
against the user's constraints, assembles a complete and compatible bundle within
budget, and returns a purchase-ready cart plus an AI-generated explanation.

The LLM never picks a product. See `INVARIANTS.md`.

---

## Project layout

```
app/
  contracts/   Pydantic v2 models — the shared data contract (IntentSpec, Product,
               DecisionTrace, …). No business logic, no I/O.
  catalog/     JSON catalog loader. Read-only at runtime.
  engine/      Deterministic decision engine. MUST NOT import app.ai or any model SDK.
  ai/          LLMGateway + AI edge components (IntentExtractor, Explainer, …).
  adapters/    Intent input adapters (Typed / Page / Ambient) → IntentSpec.
  api/         FastAPI application, routes, and Lambda handler.
tests/         Pytest suite, including boundary enforcement tests.
INVARIANTS.md  10 non-negotiable rules for the lifetime of this project.
pyproject.toml Dependency manifest and tool config.
```

---

## Quick start

```bash
# Install (Python 3.11+)
pip install -e ".[dev]"

# Run tests
pytest

# Run dev server
uvicorn app.api.main:app --reload
```

---

## Demo scenarios

| # | Scenario | Intent source | Build level |
|---|---|---|---|
| 1 | "Dinner tonight" — grocery bundle | Typed | Hero (deep) |
| 2 | "My charger broke" — compatibility check | Typed | Golden path |
| 3 | Invisible Storefront — recipe page → cart | Page URL / HTML | Built |
| 4 | Ambient — "flight tomorrow → travel kit" | Mocked event | Simulated trigger |
| 5 | "Start running" — starter kit | Typed | Range beat (shallow) |

---

## Architecture rule (one sentence)

AI at the edges, deterministic engine in the core — see `INVARIANTS.md` for the
full constraints.
