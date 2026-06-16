# Architecture Review, Scaling Roadmap & Kiro Prompts
### Evolving the Intent-to-Commerce Engine: semantic retrieval, dynamic decomposition, AWS-native, catalog growth-as-asset.
*Additive evolution of a working codebase. The deterministic engine is preserved, not replaced.*

---

## Architect's framing (read first) — the smallest set that delivers the largest gain

| Ask | Real leverage on "growth = asset" | Hackathon risk | Verdict |
|---|---|---|---|
| Semantic retrieval (embeddings + top-K) | **Decisive** — this *is* the thesis | Medium | **MUST** |
| Dynamic intent decomposition | **High** — unlocks arbitrary needs | Medium | **MUST** |
| Bedrock (Nova + Titan) via the existing gateway | High (AWS credit + preserves model-agnostic) | Low (gated by model-access enablement) | **MUST** |
| Richer + larger synthetic catalog | High (recall + intent coverage) | Low | **MUST** |
| Compatibility as structured data | Medium (correctness/faithfulness) | Low | **SHOULD** |
| DynamoDB + S3 | **Low** on the thesis; high on AWS-story optics | Medium (latency/ops; can sink demo) | **OPTIONAL / hybrid** |

**Why the growth thesis is true (state this to judges, it's the architectural punchline):** top-K retrieval makes the deterministic engine score a *constant* K candidates regardless of catalog size, so latency is flat while relevance rises. More products → more/better matches inside top-K (recall ↑). More categories → more intents coverable (coverage ↑). More metadata → better embeddings + sharper hard filters (precision ↑). Growth is monotonically positive *because scoring cost is decoupled from catalog size.*

**The non-negotiable correctness rule:** semantic similarity generates *candidates*; it never decides. Hard filters (compatibility, dietary, availability) run **after** retrieval and **before** scoring. Embeddings would rate a 60W charger "similar" to a 96W one — only the deterministic gate keeps that out.

---

# OUTPUT 1 — Architecture Review (per shortcoming)

### #1 — Template-centric design (can't handle arbitrary needs)
- **Root cause:** `goal_type → static BundleTemplate` lookup is the only path to a slot list, so anything without a template ("host a movie night," "start gardening") has no slots to fill.
- **Severity:** High for the *vision*; low for the *current demo* (demo needs all have templates).
- **Impact:** The "any need → decision" promise is unmet; the product looks narrow under improvised judge inputs.
- **Recommended fix:** Add a **dynamic decomposition fallback**. Known need → static template (unchanged). Unknown need → Nova decomposes the need into a **runtime need-template** (a list of semantic need-slots), which flows into the *same* `assemble()`. AI decomposes (allowed); the deterministic engine still selects.
- **Complexity:** Medium. Additive: one new `ai/decomposer.py` + a template-or-decompose branch in template selection. No engine rewrite.

### #2 — No real semantic retrieval (filtering ≠ RAG)
- **Root cause:** Retrieval is exact category/subcategory/compatibility matching. There is no notion of semantic closeness, so a need only finds products whose category was hard-coded into a template/slot.
- **Severity:** High — this is the core of the growth thesis.
- **Impact:** Catalog growth adds noise and scan cost rather than capability; arbitrary needs can't find products by meaning.
- **Recommended fix:** Add a **semantic candidate layer**: embed products offline (Titan); at query time embed the need (Titan via gateway), do top-K cosine/ANN over an **in-memory vector index**, then pass the candidate set into the *existing* deterministic hard-filters + scoring. Retrieval becomes semantic; **ranking stays deterministic.**
- **Complexity:** Medium. New embedding pipeline + in-memory index + a `semantic_candidates()` function; the deterministic `retrieval`/`scoring` run unchanged on the K candidates.

### #3 — Catalog scale
- **Root cause:** Demo-sized catalog loaded and *fully scanned* per request.
- **Severity:** Medium.
- **Impact:** Without top-K, growth = latency + noise. With top-K, growth = asset (see framing).
- **Recommended fix:** Expand to 500–2,000 synthetic products with rich descriptions/tags/attributes (embedding fuel). Keep loading into memory; add the top-K index so scan cost is removed. **DynamoDB is appropriate only as a system-of-record** (durability, AWS story), not as the query path — DynamoDB has no native vector search, so embeddings are stored there for persistence and loaded into the in-memory index at startup.
- **Complexity:** Low–medium (generator + schema enrichment). DynamoDB is a separate optional phase.

### #4 — AWS alignment
- **Root cause:** Original design deliberately chose hosted APIs + JSON for 48-hour velocity; the hackathon rewards AWS-native.
- **Severity:** Medium–high for *judging*; low for *function*.
- **Impact:** Missing AWS-native credit; "Amazon-compatible" story weaker.
- **Recommended fix:** Adopt **Bedrock as a new `LLMGateway` provider** (Nova for text/structured, Titan for embeddings). This satisfies AWS-native **and** preserves the model-agnostic invariant — Bedrock is just one provider behind the same interface. Add DynamoDB/S3 as the optional hybrid data tier.
- **Complexity:** Low for Bedrock-via-gateway (one provider class). Watch: **Bedrock model access must be enabled in-region first** — do this on hour zero; it can lag.

### #5 — Compatibility knowledge living in prompts
- **Root cause:** Device→connector→wattage knowledge is expressed in extractor prompt text, so it's non-deterministic, unversioned, and untestable.
- **Severity:** Medium (correctness + faithfulness risk; violates the spirit of "deterministic engine owns decisions").
- **Impact:** The charger demo's correctness depends on a prompt rather than data; brittle and not reproducible.
- **Recommended fix:** Move compatibility into **structured data** — `compatibility_metadata` on products (`provides`/`requires`) plus a small `compat_rules` table for device→requirement lookup. The extractor only *identifies the device*; the engine looks up requirements and applies them as a deterministic gate.
- **Complexity:** Low. Data + a lookup; remove compat reasoning from prompts.

### #6 — Catalog size / diversity / generalization (the synthesis)
- **Root cause:** Combination of #1 (no decomposition), #2 (no semantic retrieval), #3 (small catalog). Together they cap the product at "demo scenarios only."
- **Severity:** High — it's the architectural thesis ("more capable as the catalog grows").
- **Impact:** Without the fix, growth degrades the system; with it, growth compounds capability.
- **Recommended fix:** The combined target pipeline: `Intent → Nova understanding/decomposition → Titan embedding → semantic top-K → deterministic hard filters → deterministic scoring → assemble → DecisionTrace`. The four levers (more products → recall, more categories → coverage, more metadata → precision, more embeddings → understanding) are all positive *because* top-K decouples cost from size.
- **Complexity:** Medium overall; delivered additively across the roadmap phases below.

**DynamoDB specifics (answering the sub-questions):** appropriate as system-of-record, not query engine. Partition strategy: `PK = product_id` for get-by-id; **GSI1** `PK = category`, `SK = subcategory#product_id` for category/subcategory queries. Store the Titan embedding inline as a list/number-set attribute (≈6–12 KB for 1536 dims, well under the 400 KB item limit) — or in S3 keyed by `product_id` if you prefer slim items. Embeddings stored *alongside* products is simplest at this scale. Sessions table: `PK = session_id`. **You will not query by vector in DynamoDB** — hydrate the in-memory index at boot.

---

# OUTPUT 2 — Implementation Roadmap (hackathon-realistic, additive)

Tag key: **[MUST]** demo+thesis critical · **[SHOULD]** faithfulness · **[IF-TIME]** AWS-story/optics.

### Phase 0 — Enable Bedrock access **[MUST, hour zero]**
- **Goals:** Request/enable Bedrock model access (Nova + Titan Embeddings) in your region before writing code; it can take time to propagate.
- **Files:** none (console/IAM). **AWS:** Bedrock, IAM. **Risk:** access lag blocks everything → do first. **Testing:** a one-off `boto3` smoke call to Nova and Titan returns 200.

### Phase 1 — Bedrock provider behind LLMGateway **[MUST]**
- **Goals:** Add a `BedrockProvider` implementing `complete_json`/`complete_text` (Nova) and a new `embed(text)->vector` (Titan). Keep `FakeGateway` and any existing provider; select via env.
- **Files affected:** `app/ai/gateway.py`. **New:** `app/ai/providers/bedrock.py`. **AWS:** Bedrock (Nova, Titan). **Risk:** auth/region/model-id mistakes. **Testing:** gateway tests pass with Fake; an integration smoke test (skippable without creds) hits Bedrock.

### Phase 2 — Catalog enrichment + synthetic generator + categories **[MUST]**
- **Goals:** Extend `Product` with `description`, `tags`, `attributes`, `compatibility_metadata`, `image_url_placeholder`; expand categories (electronics, grocery, fitness, travel, home, office, gaming, study, outdoor, kitchen, personal_care, productivity, accessories) with subcategories; generate 500–2,000 synthetic products. Preserve all existing demo SKUs verbatim.
- **Files affected:** `app/contracts/product.py`, `app/catalog/*`. **New:** `scripts/generate_catalog.py`. **AWS:** none (Nova optionally to write rich descriptions). **Risk:** breaking existing demo rows → keep them pinned + a test. **Testing:** all existing engine/E2E tests still green; catalog loads; each category fillable.

### Phase 3 — Titan embedding pipeline (offline) **[MUST]**
- **Goals:** Offline script embeds each product (title + description + tags + subcategory) via Titan; writes `embeddings.json` (or to DynamoDB/S3 later). Idempotent + resumable.
- **Files:** **New** `scripts/build_embeddings.py`, `app/catalog/embeddings.{json|loader}`. **AWS:** Bedrock Titan. **Risk:** cost/latency if run at request time → **must be offline/precomputed**. **Testing:** vector count == product count; dims consistent.

### Phase 4 — In-memory vector index + semantic candidate retrieval **[MUST]**
- **Goals:** Load vectors into an in-memory index (NumPy cosine or FAISS-CPU). `engine/semantic.py` exposes `semantic_candidates(query_vector, k) -> list[Product]` — **pure**, receives a vector, never calls a model (preserves the engine import-boundary). Orchestrator embeds the query via the gateway and passes the vector in.
- **Files affected:** `app/engine/` (add `semantic.py`), `app/api/*` (embed query, pass vector). **AWS:** Titan (query embedding via gateway). **Risk:** breaking the boundary by importing `ai` into `engine` → pass the vector as an argument. **Testing:** `tests/test_boundaries.py` still passes; top-K returns plausible candidates; determinism given fixed vectors.

### Phase 5 — Wire semantic retrieval into the pipeline **[MUST]**
- **Goals:** New order: semantic top-K → **existing** deterministic hard filters → **existing** scoring → assemble. Hard filters and scoring code unchanged; they now operate on K candidates instead of the full scan.
- **Files affected:** `app/engine/assembler.py` (candidate source), `app/api/*`. **Risk:** semantic recall dropping a needed item below K → tune K per slot, and keep a deterministic fallback to category filter if top-K is empty. **Testing:** all five golden-path scenarios still pass (charger still excludes 60W via the *hard filter*, not similarity).

### Phase 6 — Dynamic intent decomposition **[MUST]**
- **Goals:** `ai/decomposer.py`: when no static template matches `goal_type`, Nova returns a **runtime need-template** (list of semantic need-slots, e.g. camping → shelter/sleep/lighting/food). The runtime template feeds the *same* `assemble()`. AI decomposes; it does not select.
- **Files affected:** template selection in `assembler.py`. **New:** `app/ai/decomposer.py`, prompt in `prompts.py`. **AWS:** Bedrock Nova. **Risk:** decomposition emitting product names instead of needs → schema-constrain it to need-slots only; validate. **Testing:** "I want to start gardening" yields ≥3 need-slots, each filled by deterministic retrieval, with a DecisionTrace.

### Phase 7 — Compatibility knowledge → structured data **[SHOULD]**
- **Goals:** Move device→requirement knowledge out of prompts into `compat_rules` + product `compatibility_metadata`; extractor only identifies the device; engine applies requirements deterministically.
- **Files affected:** `app/catalog/*`, `app/engine/retrieval.py`, `app/ai/prompts.py` (strip compat reasoning). **Risk:** regressing the charger demo → pin a test first. **Testing:** charger compatibility decided purely by data; prompt no longer contains wattage logic.

### Phase 8 — DynamoDB system-of-record (hybrid) **[IF-TIME]**
- **Goals:** A DynamoDB-backed catalog source + loader that hydrates the in-memory index at startup; behind an env flag; JSON remains the default for demo reliability.
- **Files:** **New** `app/catalog/dynamo_source.py`, `scripts/import_to_dynamo.py`. **AWS:** DynamoDB (Products PK=product_id + GSI1 category/subcategory; Sessions PK=session_id). **Risk:** demo depending on Dynamo latency → keep in-memory the hot path. **Testing:** import count matches; loader produces identical `Product` objects; demo runs with flag off.

### Phase 9 — S3 catalog management **[IF-TIME]**
- **Goals:** Store catalog snapshots + embedding inputs/outputs in S3; bulk import path.
- **Files:** **New** `scripts/s3_snapshot.py`. **AWS:** S3. **Risk:** scope creep → keep it a thin script. **Testing:** round-trip snapshot restores an identical catalog.

### Phase 10 — Large-catalog optimization + retrieval-quality validation **[MUST-lite]**
- **Goals:** Tune K, add query-embedding cache, benchmark latency at 100/1k/2k products (show flat scoring cost), and add a retrieval-quality test set (need → expected category appears in top-K). Add demo-safe fixtures.
- **Files:** `tests/test_retrieval_quality.py`, `tests/test_latency.py`, fixtures. **Risk:** none material. **Testing:** retrieval-quality ≥ threshold; latency flat across sizes; five scenarios green from fixtures offline.

---

# OUTPUT 3 — Kiro Execution Prompts (paste one at a time)

Every prompt is **additive**, preserves invariants, and ends with "stop and wait." Global rules each prompt inherits: *Obey INVARIANTS.md. Do not rewrite the deterministic engine. Product selection, ranking, hard filters, and bundle assembly stay deterministic. Retrieval may become semantic but ranking stays deterministic. Every decision still emits a DecisionTrace. `engine/` must not import `ai/` or any SDK (tests/test_boundaries.py must stay green). All five existing demo scenarios must still pass. Prefer additive changes; keep existing tests green.*

### Kiro Prompt 1 — Bedrock provider for LLMGateway
```
Obey the global rules above. Additive change only.
Add app/ai/providers/bedrock.py implementing the existing LLMGateway interface using AWS Bedrock via boto3:
- complete_text(system, user) and complete_json(system, user, schema) using a Nova model (id from env BEDROCK_MODEL_ID)
- a NEW method embed(text: str) -> list[float] using Titan embeddings (id from env BEDROCK_EMBEDDING_MODEL_ID)
Wire provider selection in gateway.py via env LLM_PROVIDER ("bedrock" | existing | "fake"). Do NOT remove FakeGateway or change method signatures used elsewhere. Region/creds from env. Add a unit test using FakeGateway (extend Fake to support embed() returning a deterministic stub vector) and a skippable integration test that hits Bedrock only when creds are present.
Files: update app/ai/gateway.py; new app/ai/providers/bedrock.py; update tests. STOP and list changes.
```
**Acceptance:** provider swappable via env; `embed()` exists on the interface + Fake; existing tests pass.

### Kiro Prompt 2 — Enrich Product schema + synthetic catalog generator + categories
```
Obey the global rules. Additive.
1) Extend the Product contract with: description:str, tags:list[str], attributes:dict, compatibility_metadata:dict (containing provides/requires), image_url_placeholder:str. Keep ALL existing fields and make new fields optional-with-defaults so existing rows still validate.
2) Add scripts/generate_catalog.py that emits 500-2000 synthetic products across categories [electronics, grocery, fitness, travel, home, office, gaming, study, outdoor, kitchen, personal_care, productivity, accessories], each with multiple subcategories, rich descriptions/tags/attributes (good embedding fuel), plausible price/rating/review_count/availability/delivery_eta.
3) PRESERVE every existing demo SKU verbatim (charger device, 96W, 60W, cable, pasta items) — merge, don't overwrite.
Add a test asserting: existing demo SKUs still present and unchanged; every category has >=1 fillable subcategory; catalog loads as typed Products.
Files: update app/contracts/product.py; new scripts/generate_catalog.py; updated catalog data; tests. STOP and list changes.
```
**Acceptance:** demo SKUs intact; ≥500 products; all prior tests green.

### Kiro Prompt 3 — Titan embedding pipeline (offline)
```
Obey the global rules. Additive, offline.
Add scripts/build_embeddings.py that, for each product, builds an embedding input string (title + description + subcategory + tags), calls gateway.embed() (Bedrock Titan), and writes app/catalog/embeddings.json mapping product_id -> vector. Make it idempotent and resumable (skip products already embedded). Add app/catalog/embeddings_loader.py exposing load_embeddings() -> dict[str, list[float]].
Do NOT call embeddings at request time anywhere — this is precompute only.
Add a test (using Fake embed) asserting vector count == product count and consistent dimensionality.
Files: new scripts/build_embeddings.py, app/catalog/embeddings_loader.py, embeddings data; tests. STOP and list changes.
```
**Acceptance:** one vector per product; dims consistent; no request-time embedding of products.

### Kiro Prompt 4 — In-memory vector index + pure semantic candidates
```
Obey the global rules (esp. the engine import-boundary). Additive.
Add app/engine/semantic.py with:
- build_index(products, embeddings) -> Index (in-memory; NumPy cosine or faiss-cpu)
- semantic_candidates(query_vector: list[float], k: int, index) -> list[Product]
This module is PURE: it receives a query_vector as an argument and must NOT import app.ai or any SDK and must NOT call a model. tests/test_boundaries.py must still pass.
Add tests: given fixed vectors, top-K is deterministic and returns the nearest products; empty index handled.
Files: new app/engine/semantic.py; tests. STOP and list changes.
```
**Acceptance:** boundary test green; deterministic top-K; no model call in engine.

### Kiro Prompt 5 — Wire semantic retrieval before deterministic gates
```
Obey the global rules. Additive wiring; do not modify scoring or hard-filter logic.
In the orchestration (api layer): embed the IntentSpec's need text via gateway.embed(), then call engine.semantic.semantic_candidates(vector, k) to produce the candidate set. Pass that candidate set INTO the existing deterministic pipeline so that hard filters (compatibility, dietary, availability) and scoring run on the candidates — NOT on a full catalog scan. If semantic candidates are empty for a slot, fall back to the existing category/subcategory filter so nothing regresses.
Critical: hard filters still execute AFTER semantic retrieval. Semantic similarity must NOT bypass compatibility — the 60W charger must still be excluded by the hard filter, not by ranking.
Update assembler/orchestration call sites only. Re-run all five golden-path tests; they must pass, with the charger exclusion still reasoned in the DecisionTrace.
Files: update app/api/*, minimal glue in app/engine/assembler.py (candidate source param). STOP and list changes.
```
**Acceptance:** five scenarios pass; charger still excluded via hard filter; scoring code unchanged.

### Kiro Prompt 6 — Dynamic intent decomposition (runtime need-template)
```
Obey the global rules. Additive; the engine still selects.
Add app/ai/decomposer.py: decompose(intent: IntentSpec) -> RuntimeTemplate, using Nova via the gateway with a schema-constrained output of NEED-SLOTS ONLY (role + target subcategory/semantic need + required flag) — it must NOT return product names, SKUs, or prices. Add a RuntimeTemplate type compatible with BundleTemplate's slot consumption.
In template selection: if a static template matches goal_type, use it (unchanged); ELSE call decompose() and feed the runtime template into the SAME assemble(). Validate the decomposition output; on invalid, fall back gracefully.
Add the prompt to prompts.py. Tests (Fake gateway): "I want to start gardening" -> >=3 need-slots -> assemble() fills them deterministically -> Bundle with DecisionTrace; assert no product names appear in the decomposition output.
Files: new app/ai/decomposer.py; update prompts.py, assembler template-selection branch; tests. STOP and list changes.
```
**Acceptance:** unknown needs produce filled bundles + traces; decomposition emits needs, never products; known templates unchanged.

### Kiro Prompt 7 — Compatibility knowledge → structured data
```
Obey the global rules. Additive + a targeted removal.
Move device->requirement knowledge OUT of prompts into structured data: add app/catalog/compat_rules.json (e.g. "MacBook Pro 14 2023" -> {connector:"USB-C", min_wattage:96}) and ensure products carry compatibility_metadata.provides/requires. The intent extractor prompt should ONLY identify the device string; remove wattage/connector reasoning from prompts.py. The engine looks up the device in compat_rules to set the hard-filter requirement deterministically.
Pin a test FIRST asserting the charger demo outcome, then refactor so it still passes with compatibility decided by data, not prompt text.
Files: new app/catalog/compat_rules.json; update app/engine/retrieval.py (lookup), app/ai/prompts.py (strip compat logic); tests. STOP and list changes.
```
**Acceptance:** compatibility decided by data; prompt free of wattage logic; charger test green.

### Kiro Prompt 8 — DynamoDB system-of-record (hybrid, flagged)
```
Obey the global rules. Additive; JSON stays the default hot path.
Add app/catalog/dynamo_source.py and scripts/import_to_dynamo.py. Products table: PK=product_id; GSI1 PK=category, SK=subcategory#product_id. Store embedding inline as a number list attribute. Sessions table: PK=session_id. The loader, behind env flag CATALOG_SOURCE=dynamo (default=json), reads all products+embeddings at STARTUP and hydrates the SAME in-memory index used by semantic.py. Do NOT move per-query retrieval into DynamoDB.
Tests: with a local/mocked Dynamo (moto), import count matches; loader yields identical Product objects to the JSON path; with flag off, nothing changes.
Files: new app/catalog/dynamo_source.py, scripts/import_to_dynamo.py; tests. STOP and list changes.
```
**Acceptance:** flag-gated; in-memory index still the query path; demo runs unchanged with flag off.

### Kiro Prompt 9 — S3 catalog snapshots / bulk import
```
Obey the global rules. Additive, thin.
Add scripts/s3_snapshot.py to push/pull catalog.json + embeddings.json to/from S3 (bucket from env S3_CATALOG_BUCKET) and a bulk-import entrypoint. No runtime dependency on S3 for the demo.
Test: snapshot round-trip restores an identical catalog (use moto). Files: new scripts/s3_snapshot.py; tests. STOP and list changes.
```
**Acceptance:** round-trip identity; no demo-time S3 dependency.

### Kiro Prompt 10 — Large-catalog optimization + retrieval-quality + latency validation
```
Obey the global rules. Additive tests/optimization; no logic rewrite.
Add: a query-embedding cache (memoize identical need strings); K tuning constants; tests/test_retrieval_quality.py with a labeled set (need -> expected category/subcategory must appear in top-K) asserting >= an agreed hit-rate; tests/test_latency.py benchmarking the deterministic core (excluding model calls) at 100/1k/2k products and asserting it stays roughly flat (proves scoring cost is decoupled from catalog size); demo-safe fixtures so all five scenarios render offline from cached gateway+embedding responses.
Files: new tests + a small cache util. STOP and summarize results. Do NOT modify engine logic to pass tests — fix data/wiring and flag anything needing a logic change.
```
**Acceptance:** retrieval-quality ≥ threshold; latency flat across sizes; five scenarios green offline.

---

# ENVIRONMENT — `.env.example` (placeholders only)

```
# --- AWS core ---
AWS_REGION=us-east-1
AWS_ACCESS_KEY_ID=YOUR_ACCESS_KEY_ID
AWS_SECRET_ACCESS_KEY=YOUR_SECRET_ACCESS_KEY

# --- LLM provider selection (model-agnostic gateway) ---
LLM_PROVIDER=bedrock            # bedrock | fake | (other configured provider)

# --- Bedrock models ---
BEDROCK_MODEL_ID=amazon.nova-pro-or-your-chosen-nova-model-id
BEDROCK_EMBEDDING_MODEL_ID=amazon.titan-embed-text-v2-or-your-chosen-titan-id

# --- DynamoDB (optional hybrid system-of-record) ---
CATALOG_SOURCE=json             # json (default, demo hot path) | dynamo
DYNAMODB_PRODUCTS_TABLE=itce-products
DYNAMODB_SESSIONS_TABLE=itce-sessions

# --- S3 (optional snapshots / bulk import) ---
S3_CATALOG_BUCKET=itce-catalog-bucket-name

# --- Vector / retrieval ---
VECTOR_INDEX_NAME=itce-in-memory-index
RETRIEVAL_TOP_K=50
EMBEDDING_DIM=1024              # set to match your Titan model's output dim

# --- App ---
API_BASE_URL=http://localhost:8000
LOG_LEVEL=info
```
*Confirm `BEDROCK_*` model ids and `EMBEDDING_DIM` against the Bedrock model you enable in your region (Phase 0) — ids and dims differ by model version.*

---

## Migration risk register (keep visible)
- **Bedrock access lag** → enable on hour zero (Phase 0).
- **Semantic recall dropping a required item below K** → fallback to category filter; tune K; keep hard filters authoritative.
- **Compatibility regression during refactor** → pin the charger test before Phase 7.
- **Demo depending on DynamoDB/S3 latency** → flag-gated; in-memory remains the hot path.
- **Decomposition emitting products** → schema-constrain to need-slots; validate.
- **Breaking working scenarios** → every prompt re-runs the five golden paths; additive only.

> **One-line summary:** add semantic top-K retrieval + dynamic decomposition + Bedrock-via-gateway (the levers that make growth an asset), keep DynamoDB/S3 as an optional flagged hybrid, and never let semantic similarity override the deterministic compatibility/dietary gates.