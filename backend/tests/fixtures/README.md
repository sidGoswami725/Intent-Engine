# tests/fixtures — cached demo responses

These JSON/text files are the canonical fixture responses for the five locked
demo scenarios.  They are loaded by `tests/test_e2e.py` so that end-to-end
tests never depend on a live model.

| File | Used by scenario | Content |
|---|---|---|
| `intent_charger.json` | Scenario 2 — charger | FakeGateway JSON fixture (IntentExtractor response) |
| `intent_pasta_vegan.json` | Scenario 1 — pasta/vegan | FakeGateway JSON fixture (IntentExtractor response) |
| `page_recipe_pomodoro.json` | Scenario 3 — Invisible Storefront | FakeGateway JSON fixture (PageRecipeExtractor response) |
| `intent_running.json` | Scenario 5 — running kit | FakeGateway JSON fixture (IntentExtractor response) |
| `explain_stub.txt` | All scenarios | FakeGateway text fixture (Explainer response) |

Ambient (Scenario 4 — flight) uses the rule-table adapter and requires NO
model fixture — the adapter is fully deterministic code.

## Update policy
Update a fixture only when the IntentSpec schema or PageRecipeExtractor schema
changes, or when the canned demo input text changes.  Never edit fixtures to
make a failing test pass — fix the root cause instead.
