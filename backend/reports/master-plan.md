# Intent-to-Commerce Engine — Backend & AI Architecture Blueprint
### Implementation-ready. No frontend. No Mermaid. Built for direct execution in Claude Code / Cursor.
*Source of truth: the locked scope document. Scope is not revisited here — only built.*

---

## ARCHITECTURAL THESIS (the one rule that governs everything below)

> **AI at the edges, deterministic engine in the core.** The LLM converts messy input into a structured `IntentSpec` (in) and renders a structured decision trace into natural language (out). **Everything between — retrieval, constraint scoring, compatibility, ranking, bundle assembly — is deterministic code.** The LLM never selects a product or a price.

This buys: grounding (no hallucinated SKUs), reproducibility, sub-second core latency, a real "engine" story, and an analytics-ready decision trace. It is also the single thing that separates this from the 40 chatbot-wrapper submissions.

---

# 0. One-Page Executive Summary

**1. What exactly are we building?**
A backend pipeline — the *Intent-to-Commerce Engine* — that accepts a need from any input source (typed, a web page, or an ambient signal), normalizes it to a canonical `IntentSpec`, and runs a deterministic decision engine that retrieves candidates, scores them against the user's constraints, assembles a complete and compatible bundle within budget, and returns a purchase-ready cart plus an AI-generated explanation. The shopping session collapses to a single confirm.

**2. Why it is different**
- **vs. Rufus:** Rufus is a conversational Q&A assistant *on top of* Amazon's existing search and catalog — it answers questions and points you toward products, but *you still run the session* (browse, compare, decide, add to cart). We *eliminate* the session: need → cart in one confirm, and we accept intent from non-search surfaces (a page, an ambient signal) Rufus doesn't touch.
- **vs. ChatGPT shopping assistants:** those are a single LLM call → a plausible-looking list, ungrounded, hallucination-prone, with no deterministic constraint satisfaction and no guarantee of compatibility or completeness. We ground every selection in a structured catalog with a deterministic scoring + compatibility engine — explainable and reproducible, not a vibe.
- **vs. standard recommendation engines:** collaborative filtering optimizes *correlation* ("customers like you also bought"), needs behavioral history, and surfaces single items into a browsing feed. We are *intent-driven* (works cold, zero history), *constraint-satisfying* (budget, diet, compatibility), and *bundle-oriented* (a complete solution to a need, not a ranked feed).

**3. Alignment with the quick-commerce brief**
Immediate need → purchase-ready in seconds, with search, browsing, and manual comparison removed. Two LLM calls bracket an in-memory deterministic core, so the critical path is genuinely seconds. The output is a single confirm — exactly "complete their purchase within seconds."

**4. Why Amazon would care**
Defends the *decision layer* against agentic disintermediation (own the intent→decision step or become a fulfillment backend); lifts conversion and kills decision-fatigue abandonment; is **monetization-compatible** (a sponsored term rides *inside* the deterministic scoring function, it doesn't require breaking the experience); and opens new top-of-funnel via ambient and in-context intent capture.

**5. Why it could become a core Amazon capability**
It is a *layer*, not an app. The same engine sits under any surface — the Amazon app, Alexa, Fresh/Now, or any content page — because intent is normalized to one representation and the engine is source-agnostic. Demonstrating multiple intent sources + multiple categories on one engine is the proof.

---

# Section 1 — Product Flow (per scenario)

**The universal pipeline (identical for all five scenarios):**

```
Intent Source → [Adapter] → IntentSpec → [Template Select] → [Retrieve] →
[Score] → [Rank] → [Assemble + Compatibility + Budget] → DecisionTrace →
[Explain] → Purchase-ready Cart → Confirm
```

Only the **first box (the adapter)** and the **catalog slice / template** change between scenarios. Everything from `IntentSpec` onward is the same code path. That is the whole architecture in one sentence — and the thing to make visibly obvious to judges.

| Scenario | Intent source / adapter | AI used | Template | Catalog slice | What's distinctive internally |
|---|---|---|---|---|---|
| **1. Dinner Tonight (hero)** | Typed: "pasta for 4 tonight, one veg" | Intent extraction; explanation | `recipe_*` (slots = ingredients × servings) | Grocery (~60–100) | Slot fill scaled by servings; dietary substitution; subtract `owned_items` |
| **2. Charger broke** | Typed: "my MacBook charger broke" | Intent extraction; explanation | `single_item` | Electronics (~15–25, incl. devices + good/bad chargers) | **Deterministic compatibility check** (connector + min wattage) is the headline |
| **3. Invisible Storefront** | Web page (URL or pasted HTML) → recipe | Page→recipe extraction; intent; explanation | `recipe_*` | reuses grocery | Only new code = page→IntentSpec adapter; rest identical to #1 |
| **4. Ambient** | **Mocked** event JSON (flight tomorrow) | intent (optional); explanation | `kit_travel` | Travel (~20–30) | Event→IntentSpec rule map; signal mocked, engine real |
| **5. Range (Start Running)** | Typed: "I want to start running" | Intent extraction; explanation | `kit_running` | Fitness (~20–30) | Larger multi-slot kit; framed as *range*, not "seconds" |

**Per-scenario internal trace (Scenario 2, worked):**
`"my MacBook charger broke"` → **intent extraction (AI)** → `IntentSpec{goal_type: replacement, category: electronics, attributes:{device:"MacBook Pro 14 2023"}, constraints:{compatibility_target:{connector:"USB-C", min_wattage:96}}}` → **template** `single_item` → **retrieve** all chargers in catalog → **hard filter** keep where `provides.connector == "USB-C" AND provides.wattage >= 96 AND availability == in_stock` (this eliminates the 60W charger deterministically — the demo's "aha") → **score** survivors by rating/price/delivery → **rank** → **assemble** (top charger + optional compatible cable, check budget) → **DecisionTrace** with selected + rejected("60W: below required wattage") → **explanation (AI)** "We picked the 96W USB-C because your 14″ MacBook Pro needs at least 96W; we excluded the 60W even though it was cheaper because it would charge too slowly under load." → cart → confirm.

---

# Section 2 — Complete System Architecture

**Component hierarchy (top → bottom):**

```
┌─ API LAYER ─────────────────────────────────────────────┐
│  POST /intent   POST /ambient/simulate   POST /confirm   │
│  (single engine entrypoint; adapter chosen by `source`)  │
├─ INTENT ADAPTER LAYER  ◄── the "same engine" proof ──────┤
│  TypedAdapter   PageAdapter   AmbientAdapter             │
│        └────────── all emit → IntentSpec ───────────┘    │
├─ AI LAYER (provider-agnostic LLMGateway)                 │
│  • IntentExtractor   • PageRecipeExtractor  • Explainer  │
├─ RETRIEVAL LAYER                                         │
│  CatalogIndex (in-memory) + optional VectorIndex         │
├─ DECISION LAYER (deterministic)                          │
│  ConstraintScorer → Ranker                               │
├─ BUNDLE LAYER (deterministic + rules)                    │
│  TemplateSelector → SlotFiller → CompatibilityChecker →  │
│  BudgetOptimizer → DecisionTrace                          │
├─ EXPLAINABILITY LAYER                                    │
│  TraceRenderer → Explainer(AI) [grounded in trace]       │
├─ DATA LAYER                                              │
│  catalog.json · templates.json · compat_rules · events   │
│  · sessions/carts · analytics events                     │
└─ ANALYTICS LAYER                                         │
   time_to_bundle, constraints_satisfied, confirm_rate
```

**Request flow:** client → `POST /intent {source, raw_input|url|html|event}` → API routes to the matching **adapter** → adapter produces `IntentSpec` → engine: TemplateSelector → Retrieval → Scorer → Ranker → SlotFiller → CompatibilityChecker → BudgetOptimizer → `DecisionTrace` → Explainer → response `{intent_spec, bundle, decision_trace, explanation}`. `POST /confirm {bundle_id}` flips cart → order (mock fulfillment) and logs the analytics event.

**Data flow:** raw input is the *only* thing that differs per source; the **adapter is the funnel** where typed text, page HTML, and ambient events converge into one `IntentSpec`. From there a single in-memory data path (catalog + templates + compat rules) feeds a single deterministic engine. Nothing downstream knows or cares where the intent came from — which is exactly why one engine serves three input surfaces. **Make this funnel explicit in the deck: three arrows in, one engine, four carts out.**

---

# Section 3 — AI Architecture

**Decision: hosted LLM API, fronted by a thin provider-agnostic `LLMGateway`. Primary = Claude API; OpenAI/Gemini are drop-in via the same interface. Do NOT use Bedrock; do NOT self-host open-source.**

| Option | Verdict for a 48h hackathon |
|---|---|
| **Claude API** | ✅ **Primary.** Strong structured-output / tool-use reliability (critical for `IntentSpec` JSON), excellent instruction following, and the team is already in Claude Code |
| OpenAI API | ✅ Keep as drop-in alternate behind the gateway (good structured outputs / function calling) |
| Gemini API | ✅ Drop-in alternate; useful if a free quota helps |
| Open-source (self-hosted) | ❌ GPU provisioning + serving eats hours for zero demo benefit at this scale |
| Bedrock | ❌ Extra setup/permissions overhead; the brief said don't assume it; hosted APIs are faster to ship |

**The gateway is one function** so the whole app is model-agnostic and vendor-swappable in one line:
```python
class LLMGateway:
    def complete_json(self, system: str, user: str, schema: dict) -> dict: ...   # structured
    def complete_text(self, system: str, user: str) -> str: ...                  # explanation
# provider chosen by env var; prompts live outside the call sites
```

| AI component | Model class | Purpose | Input | Output | Why |
|---|---|---|---|---|---|
| **IntentExtractor** | Strong (e.g., Claude mid/large) | NL/event → structured intent **+ constraints in one call** | raw_input + source context | `IntentSpec` JSON | Schema adherence is make-or-break; fold constraint extraction in to save a round-trip (latency) |
| **PageRecipeExtractor** | Strong | Page text → `{recipe, ingredients[], quantities}` | page HTML/text | recipe object → IntentSpec | Robust unstructured→structured; reused as adapter |
| **Explainer** | Fast/cheap | DecisionTrace → "why this / why not that" | DecisionTrace JSON | short NL string | Grounded in the trace, so it *cannot* invent products or reasons |
| **BundleGenerator** | **none — deterministic** | assemble the bundle | — | — | **Deliberately not the LLM.** This is the engine claim |

**Latency budget (how "seconds" is achieved):** exactly **two LLM calls on the critical path** (extract, explain). Everything between is in-memory deterministic (single-digit ms). Stream/return the bundle *before* the explanation so the cart appears in ~1 call's latency and the explanation fills in. Cache extraction results for the canned demo inputs as a safety net.

---

# Section 4 — Decision Engine Design (the centerpiece)

**AI vs deterministic vs rule-based — explicit:**

| Stage | Type | Notes |
|---|---|---|
| Intent + constraint extraction | **AI** | one structured call → `IntentSpec` |
| Template selection | **Rule-based** | `goal_type → template` lookup |
| Candidate retrieval | **Deterministic** | hard filters + optional vector similarity |
| Constraint scoring | **Deterministic** | weighted formula (below) |
| Ranking | **Deterministic** | argmax per slot |
| Bundle assembly | **Deterministic + rules** | slot fill, compatibility, budget |
| Compatibility check | **Rule-based** | `provides`/`requires` capability match |
| Budget optimization | **Deterministic** | greedy swap to next-best cheaper |
| Explanation | **AI** | renders the trace |

**Core data structures (directly implementable):**

```json
// IntentSpec — the canonical intermediate everything funnels into
{
  "intent_id": "uuid", "source": "typed|page|ambient", "raw_input": "string",
  "goal_type": "recipe|replacement|kit|single_item",
  "category": "grocery|electronics|travel|fitness",
  "attributes": { "dish": "pasta", "device": "MacBook Pro 14 2023", "activity": "running" },
  "constraints": {
    "budget_total": 30.0, "currency": "USD",
    "dietary": ["vegetarian"], "servings": 4, "deadline": "tonight",
    "compatibility_target": { "connector": "USB-C", "min_wattage": 96 }
  },
  "owned_items": ["olive oil", "salt"], "urgency": "high"
}
```
```json
// Product (catalog row)
{
  "id": "sku_001", "title": "Barilla Penne 500g", "category": "grocery",
  "subcategory": "pasta", "price": 1.99, "rating": 4.6, "review_count": 1203,
  "availability": "in_stock", "delivery_eta_min": 15,
  "attributes": { "weight_g": 500 },
  "dietary_flags": ["vegetarian","vegan"],
  "provides": { "connector": null, "wattage": null }, "requires": {},
  "tags": ["pasta","dinner"], "sponsored": false, "image_url": "..."
}
```
```json
// BundleTemplate (recipe shown; kit = slots of categories; single_item = one slot)
{
  "template_id": "recipe_pasta_pomodoro", "type": "recipe", "servings_base": 2,
  "slots": [
    {"role":"pasta","subcategory":"pasta","qty_per_serving":125,"unit":"g","required":true},
    {"role":"sauce","subcategory":"canned_tomato","qty_per_serving":200,"unit":"g","required":true},
    {"role":"cheese","subcategory":"cheese","qty_per_serving":20,"unit":"g","required":false,
     "dietary_substitutions":{"vegan":"vegan_cheese"}}
  ]
}
```

**Compatibility rule (deterministic capability match):**
```
compatible(candidate, target) :=
   candidate.provides.connector == target.connector
   AND candidate.provides.wattage >= target.min_wattage
```

**Scoring (per candidate, per slot):**
```
# 1) HARD FILTERS (eliminate): category/subcategory match, dietary_flags ⊇ constraints.dietary,
#    compatibility satisfied, availability == in_stock, meets deadline (delivery_eta_min ok)
# 2) SOFT SCORE on survivors:
score = 0.35*rating_norm + 0.30*price_fit + 0.20*delivery_norm
      + 0.10*popularity_norm + 0.05*sponsored_boost
  price_fit     = 1 - min(price / slot_budget, 1)
  delivery_norm = 1 - min(delivery_eta_min / 60, 1)
  popularity_norm = min(review_count / 2000, 1)
# pick argmax per slot
```
**Budget optimization (deterministic):** if `sum(selected.price) > budget_total`, greedily swap the highest-priced *non-required-quality* slot to its next-best cheaper survivor until within budget; if impossible, return best-effort + flag in trace. `sponsored_boost` is a tunable weight — set to 0 for the demo's neutral runs, mention it as the monetization hook.

**DecisionTrace (bridge to explanation + analytics):**
```json
{
  "intent_id":"...", "totals":{"price":12.4,"budget":30,"delivery_eta_min":15},
  "selected":[{"slot":"pasta","sku":"sku_001","score":0.91,"reasons":["top rating","cheapest in-stock"]}],
  "rejected":[{"slot":"charger","sku":"sku_60w","reason":"below required wattage (60<96)"}],
  "constraints_satisfied":["vegetarian","budget","servings=4"], "time_ms":380
}
```
The Explainer receives *only* this trace, so its output is always grounded and reproducible.

---

# Section 5 — Product Catalog Strategy

**Counts (~150–200 items total, matching the locked scope):** grocery 60–100 (serves Scenarios 1 & 3) · electronics 15–25 (Scenario 2 — *must* include devices + correctly-tagged compatible & incompatible chargers/cables) · travel 20–30 (Scenario 4) · fitness 20–30 (Scenario 5).

**Required attributes:** every product carries the `Product` schema above. The two fields that earn the "engine" label are `dietary_flags` (grocery) and `provides`/`requires` (electronics) — these are what the deterministic filters act on.

**Templates:** `templates.json` holds 3–5 recipe templates + `kit_travel` + `kit_running` + the trivial `single_item`.

**Storage — comparison and recommendation:**

| Option | Verdict |
|---|---|
| **JSON files loaded into memory** | ✅ **Recommended.** 150–200 items fit in memory trivially; zero infra; instant iteration; no network latency on the critical path (helps "seconds"); deterministic |
| DynamoDB | ❌ for catalog at this scale (ops overhead, no demo benefit). ✅ *optional* for sessions/carts/analytics only |
| PostgreSQL | ❌ overkill; setup cost with no demo payoff |
| Vector DB (service) | ❌ as a service. ✅ as an **in-process** index (precompute embeddings, cosine in NumPy / tiny FAISS) *only if* fuzzy retrieval is needed for free-text slots |

**Recommendation:** load `catalog.json` + `templates.json` into memory at startup; build a small in-process vector index over `title+tags` for fuzzy slot matching (optional, only where keyword filters are insufficient). Keep the schema **DB-shaped** so the "this scales to DynamoDB/OpenSearch unchanged" claim is true for judges — you get the scalability story without paying the 48-hour tax.

---

# Section 6 — Invisible Storefront Architecture

**Goal:** Recipe page → commerce layer → bundle. **Recommendation: URL/HTML ingestion as the real adapter, plus one hosted demo page for the visual moment.**

| Option | Verdict |
|---|---|
| **URL / HTML ingestion** (`POST /intent {source:"page", url|html}`) | ✅ **Build this.** Server takes the page, `PageRecipeExtractor` (AI) → recipe → IntentSpec → engine. Honest, robust, demoable, and a *true* adapter |
| Embedded demo page (we host a recipe page with a "build this cart" call to the API) | ✅ **Also build — for the demo only.** Makes it look magical without extension risk |
| Browser extension | ❌ Packaging, permissions, cross-origin pain, fragile live — eats hours for no extra credibility |

**Why this combination:** URL ingestion *is* the architecture (page context is just another intent source); the hosted page is the *theater*. **Demo-safety rule:** pre-fetch and **cache the demo page's HTML** (many recipe sites block live scraping) and keep a pasted-HTML fallback path, so a network/anti-bot failure can never break the live demo.

---

# Section 7 — Ambient Commerce Architecture

**Honest framing: the signal is mocked, the engine is real.** No calendar/weather integration.

**Event format:**
```json
{ "event_type": "flight|rain_forecast|calendar_event",
  "timestamp": "ISO-8601",
  "payload": { "depart": "BLR", "dest": "DEL", "duration_hrs": 2, "date": "tomorrow" } }
```
**Trigger flow:** `POST /ambient/simulate {event}` (or a demo button) → **AmbientAdapter** maps `event_type → IntentSpec` via a small rule table (`flight → kit_travel` with attributes from payload; `rain_forecast → rain_essentials`; `calendar_event:"team dinner" → snacks_kit`) → **the same engine** → bundle "surfaced proactively." Ship 2–3 canned events.

**Integration path / honesty:** the adapter is production-shaped (an event → IntentSpec mapper is exactly what a real signal bus would feed), so the only mocked piece is the *event source*. Say that plainly if asked; never imply real prediction. (Optional stretch: wire one real weather API call — but keep the canned events as the demo default for reliability.)

---

# Section 8 — Infrastructure & Deployment

**Constraint: free-tier AWS. Reality check: your only real cost is LLM API calls (pennies at demo volume); every AWS piece below sits inside free tier at demo scale.**

**Minimum viable, professional-looking infra:**

| Service | Use | Verdict |
|---|---|---|
| **API Gateway + Lambda (container image)** | the engine API (FastAPI via Mangum) | ✅ **Recommended.** Serverless, free-tier, professional. LLM latency dominates, so Lambda cold start is noise |
| **S3 + CloudFront** | host the demo recipe page + static assets; optionally serve `catalog.json` | ✅ **Recommended** |
| **DynamoDB** | sessions / carts / analytics events *only* | ◻ **Optional** (free-tier friendly). Else keep in-memory |
| EC2 / ECS-Fargate | single always-on app | ◻ **Fallback** — if Lambda packaging fights you at ~hour 30, drop the same FastAPI app onto one `t3.micro` or a single Fargate task |
| Cognito | auth | ❌ Skip — mock a single demo user |
| OpenSearch | vector/search | ❌ Skip — in-process index |

**Recommended target:** **API Gateway + Lambda + S3/CloudFront**, app written as **plain FastAPI** so it runs *identically* locally during dev and on Lambda for the demo (local↔Lambda parity is the biggest demo de-risker). Secrets (LLM key) in Lambda env var / SSM. Catalog bundled in the image or loaded from S3 at init. **One Lambda, one gateway, one bucket — that's the whole footprint.**

---

# Section 9 — AI-Assisted Development Plan

| Subsystem | AI-generate | Manual | Hardcode | Mock |
|---|---|---|---|---|
| **Catalog + templates** (`catalog.json`, `templates.json`) | ✅ generate the 150–200 items + attributes + recipes/kits | **verify the charger compat pairs** (must be right on stage) | recipe templates for hero | — |
| **IntentSpec schema** | scaffold | own it | — | — |
| **Decision engine** (scorer, ranker, slot filler, compat, budget) | scaffold + tests | **own correctness; verify golden paths** | scoring weights (start values) | — |
| **LLMGateway + prompts** | scaffold + provider adapters | **tune extraction prompt** (critical) | — | — |
| **Adapters** (Typed/Page/Ambient) | ✅ generate | review | event→IntentSpec rule table | **ambient signal**; **cache page HTML** |
| **API layer** (FastAPI routes) | ✅ generate | review | — | **/confirm** = state change + confirmation, no real payment |
| **Infra** (SAM/Serverless/CDK + deploy script) | ✅ generate | verify deploy early | — | — |
| **Explainer prompt** | draft | tune tone/length | — | — |
| **Tests** | ✅ generate golden-path tests for all 5 scenarios | — | — | (these *are* your demo-safety net) |

**Hardcode list:** demo input examples, hero recipe templates, canned ambient events, default budgets, plausible static delivery ETAs.
**Mock list:** ambient signals, user identity/auth, payment & fulfillment (`/confirm` returns an order id + ETA), cached demo-page HTML.

**48-hour build sequence (3–5 people):**
- **H0–4 — Skeleton & contract.** Lock `IntentSpec`, `Product`, `DecisionTrace`, API contract. Stub endpoints returning fixtures so the (separately-built) frontend can integrate immediately. Deploy the empty Lambda *now* to surface infra pain early.
- **H4–16 — The engine (highest priority).** Retrieval + scorer + ranker + slot filler + compatibility + budget, all deterministic, all unit-tested on the **charger** and **dinner** golden paths. This is the IP; get it correct before anything pretty.
- **H10–20 (parallel) — AI edges.** LLMGateway + IntentExtractor (structured) + Explainer (from trace). Tune the extraction prompt against the 5 canned inputs.
- **H16–28 — Adapters.** TypedAdapter (free), then PageAdapter + hosted demo page (cache the HTML), then AmbientAdapter + canned events.
- **H24–34 — Catalog hardening + scenario 5.** Fill/verify catalog; add running kit; run all five end-to-end.
- **H34–42 — Demo-proofing.** Golden-path scripts, cached LLM responses for canned inputs, recorded backup video, latency check (hero < ~10s on stage).
- **H42–48 — Deck + rehearsal.** The narrative arc from the scope doc; rehearse twice; freeze code.

**Team split:** 1–2 on the deterministic engine (the IP), 1 on AI edges + prompts, 1 on adapters + demo page + infra, 0.5 on catalog/data + demo-proofing. Engine and AI edges proceed in parallel against the frozen `IntentSpec`/`DecisionTrace` contract.

**Ownership of tradeoffs:** if anything slips, protect the **dinner + charger** golden paths and the **one-engine-three-adapters** story; sacrifice scenario 5 depth, then ambient, then the live page fetch (fall back to cached HTML). Never sacrifice the deterministic core — it *is* the differentiator.

---

> **Build order in one line:** contract → deterministic engine → AI edges → adapters → catalog → demo-proof → deck. Get the engine right; the engine is the product.