# 48-Hour Feasibility & Scope Decision
### For the Amazon "Delivery is fast. Shopping isn't." hackathon
*Written jointly as: Amazon Principal PM · Hackathon Judge · Staff Software Architect · Senior AI Engineer · Startup CTO.*
*Source of truth: the prior problem-space analysis. No architecture is designed here — scope only.*

---

## 0. The brutal reality of "48 hours" (read first)

| Stated | Actual |
|---|---|
| 48 hours | ~30–36 *productive* hours after team setup, sleep, food, debugging, integration, and rehearsal |
| "Build a product" | Build a **demo**. The codebase is barely inspected; the 4-minute demo is 80% of the score |
| AI coding tools + AWS credits | Accelerate *boilerplate*, not *judgment, data, or integration*. They do not save you from scope creep |
| 3–5 people | Realistically 1–2 on the core engine, 1 on UI, 1 on data/demo prep, 0.5 lost to coordination |

**The central trap of this challenge:** what is fast to build (an LLM chatbot over search) scores *lowest* on Technical Architecture and Innovation — judges from Amazon see through wrappers instantly. What scores *high* (a real decision/constraint engine, compatibility, confidence) is exactly where 48 hours collapses. **The win condition is finding the scope that *looks* like deep engineering, *is* demoable, and is *actually* achievable — usually by pre-computing the hard parts.**

---

## 1. The reframe that decides everything

The ten "opportunity areas" are **not ten products.** Treating them as a menu to pick from is the first mistake most teams make. They decompose into **one spine, two modes, two garnishes, and a future deck:**

```
              ┌─────────────────── THE SPINE (one coherent flow) ───────────────────┐
  Need Articulation  →  Constraint-Aware Decision  →  Outcome→Bundle  →  Confidence/"Why this"
              └──────────────────────────────────────────────────────────────────────┘
   MODES (same engine, different entry):  Emergency Mode  ·  Life-Event (a bundle flavor)
   GARNISHES (optional input):            Multimodal capture
   FUTURE DECK (do NOT build):            Predictive · Trust/Fraud · Monetization-aware · B2B
```

Why this matters: **Need Articulation built *alone* is just a chatbot** (low score). **Outcome→Bundle built *alone* needs a compatibility graph you don't have** (high risk). Built *together as a spine*, each covers the other's weakness — the intent layer gives the bundle its "wow," the decision/confidence layer gives the chatbot its engineering substance. **The combination is buildable and impressive; the atoms individually are either weak or risky.**

---

## 2. Prioritization Matrix

Scored 1–5. **Complexity** and **Implementation Risk** are *lower-is-better* (inverted in the total). **Build Score** = CustomerValue + Innovation + DemoImpact + JudgeCare + Feasibility48h + Scalability + (6−Complexity) + (6−Risk). Max = 40.

| Opportunity | Cust. value | Innov. | Complexity ↓ | Impl. risk ↓ | Demo impact | Scalability | Judges care | Feasible 48h | **Build Score /40** |
|---|:--:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|
| **Need Articulation Layer** | 5 | 4 | 2 | 2 | 4 | 5 | 4 | 5 | **35** |
| **Emergency Mode** | 4 | 4 | 2 | 1 | 5 | 3 | 4 | 5 | **34** |
| **Decision Confidence Engine** | 5 | 5 | 4 | 4 | 4 | 5 | 4 | 3 | **30** |
| **Outcome-to-Bundle** | 5 | 4 | 4 | 4 | 5 | 4 | 5 | 3 | **30** |
| **Multimodal Shopping** | 4 | 5 | 3 | 4 | 5 | 4 | 4 | 3 | **30** |
| **Constraint-Aware Comparison** | 4 | 3 | 3 | 3 | 3 | 4 | 4 | 4 | **28** |
| **Life-Event Shopping** | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 2 | **26** |
| **Monetization-Aware Agent** | 3 | 4 | 4 | 3 | 2 | 5 | 5 | 2 | **26** |
| **Trust Synthesis** | 4 | 3 | 3 | 3 | 3 | 4 | 2 | 3 | **25** |
| **B2B Procurement** | 4 | 3 | 4 | 3 | 2 | 4 | 2 | 2 | **22** |
| **Predictive Shopping** | 4 | 3 | 5 | 5 | 2 | 4 | 3 | 1 | **19** |

> **How to read this:** the matrix ranks *components*, and it confirms the spine — Need Articulation + Decision/Confidence + Outcome→Bundle cluster at the top, with Emergency Mode as the highest-feasibility self-contained beat and Multimodal as the highest-wow optional input. **Do not read it as "build the top 1–2 and stop"** — build the *coherent combination* of the top cluster, which is the spine.

---

## 3. Per-opportunity verdict (brutally honest)

**Need Articulation Layer — BUILD (spine core).** Mostly structured LLM extraction; highly feasible. *The only risk is that it looks like a chatbot* — kill that by making the structured spec **visibly crystallize** on screen (constraints, budget, use-case populating in real time). That visible structure is what turns "chatbot" into "engine."

**Decision Confidence Engine — BUILD PARTIAL (the explainability, not the score).** "Why this / why not that" is feasible and high-value. A numeric *confidence %* is a **trap** — judges will (correctly) call it arbitrary. Ship explainable trade-off reasoning grounded in the captured constraints; skip fabricated confidence numbers.

**Outcome-to-Bundle — BUILD (spine payoff), but BOUND IT.** This is your hero demo moment ("I want to start X" → complete compatible kit). Open-domain compatibility is *not* buildable in 48h. Feasible only if you **pre-curate 1 hero domain** (e.g., home gym / creator setup / new desk setup) with a hand/LLM-built compatibility layer. Bounded = killer demo. Unbounded = broken demo.

**Emergency Mode — STRONG OPTIONAL (best second beat).** Self-contained, scriptable, visceral, low-risk, high demo impact. Its ceiling *alone* is "feature, not platform," but as the **second demo beat off the same engine** it shows range cheaply. Include if time allows after the spine works.

**Constraint-Aware Comparison — BUILD AS A SLICE.** It's the visible mechanism *inside* the decision step ("watch it re-rank as my priorities change"). Don't build a standalone comparison tool; fold it into the spine. Bottleneck is attribute data → solved by the curated catalog.

**Multimodal — GARNISH ONLY.** One photo-to-intent moment ("this, but cheaper / for a beginner") is a huge wow and feasible *as an input* to the spine. As the *whole product* it's risky (image→catalog matching). One cherry-picked, rehearsed multimodal entry point = high reward; building the matching pipeline robustly = time sink. Include only as a stretch.

**Life-Event Shopping — DON'T BUILD SEPARATELY.** It *is* Outcome→Bundle at larger scope and is a scope-creep monster ("moving home" is enormous). At most, use a life-event framing as the *demo scenario* for the bundle. Otherwise → future deck.

**Trust Synthesis — POSTPONE.** Review summarization is *already shipped by Amazon* (low novelty) and real fraud detection is hard + needs data you don't have. Future deck.

**Predictive Shopping — POSTPONE (lowest score, do not attempt).** Real prediction needs consumption history you don't have; faking the data is theater judges see through. Pure future-vision slide.

**Monetization-Aware Agent — POSTPONE, but SAY IT OUT LOUD.** Highest *business* impact, lowest demo appeal. Don't build it — but mention in the vision/Q&A that your decisions remain monetization-compatible. *This one sentence signals Amazon-grade thinking and beats most polished demos in the judges' minds.*

**B2B — SKIP.** High value, low hackathon fit, narrow demo, weak novelty for this audience.

---

## 4. Direct answers

### A. Definitely in the MVP
1. **Need Articulation** — vague goal/constraints → a **visibly structured spec.**
2. **Constraint-Aware Decision slice** — the spec drives a weighted, re-rankable shortlist.
3. **Outcome→Bundle for ONE bounded hero domain** — the spec assembles a complete, compatible kit.
4. **Explainable "why this / why not that"** — confidence via *reasoning*, not a fake number.
5. **A pre-curated catalog (50–200 items) for the hero domain** — the single biggest feasibility lever (see §6).

### B. Remove (do not build)
- Numeric confidence scores. Predictive shopping. Fraud detection. B2B. Separate life-event planner. Live Amazon catalog integration. Open-domain compatibility. Real review-corpus ingestion.

### C. Postpone to future-vision slides
- Consent-based predictive replenishment & autonomy · Trust/fraud synthesis · Monetization-aware agent (mention verbally) · Full multimodal pipeline · Full life-event project planner · Ambient/voice · B2B procurement.

### D. The combination that maximizes all four judging criteria *while buildable*
| Judging criterion | Covered by |
|---|---|
| **Customer obsession** | Spine attacks decision-layer pain (stages 3–10), not the already-solved checkout |
| **Innovation** | Intent→spec→bundle with explainable trade-offs is genuinely novel vs. the chatbot pack |
| **Technical architecture** | Structured extraction + constraint-scored retrieval + compatibility + explanation = a real *engine*, not a wrapper |
| **Vision** | The same engine visibly generalizes to Emergency Mode + a future deck (predictive, multimodal, monetization-aware) |

**Optimal feature set, in build priority order:**
> **Core (must work):** Need Articulation → visible spec → constraint-scored shortlist → Outcome→Bundle (1 hero domain) → "why this" explanation.
> **Stretch beat 1:** Emergency Mode as a second entry into the same engine.
> **Stretch beat 2:** one rehearsed Multimodal entry point.
> **Vision deck:** predictive · monetization-aware · trust · life-event · B2B.

---

## 5. FINAL DECISION

> ## ▶ Option 2: The full vision is NOT feasible in 48 hours.
> **Building all ten areas guarantees a broad, broken, wrapper-grade demo. The optimal reduced scope is the intent-to-confident-decision spine, demoed on one bounded hero domain.**

### The exact reduced scope to build

**Product (one sentence):** An engine that turns a customer's vague goal into a structured spec, then assembles and explains a complete, compatible purchase — demonstrated end-to-end on **one** bounded hero scenario.

**Must-build (the MVP that must work flawlessly in the demo):**
1. Natural-language/goal capture that produces a **visibly forming structured spec** (use-case, constraints, budget, skill level).
2. A **constraint-scored, re-rankable shortlist** over the curated catalog (the visible "decision" mechanism).
3. **Outcome→Bundle** assembly for the hero domain — a complete, compatible kit, within budget.
4. **Explainable "why this / why not that"** grounded in the captured constraints (no numeric confidence score).
5. A clean front-end that makes 1–4 feel like *one effortless flow*, plus a curated catalog (50–200 items) for the hero domain.

**Pick ONE hero domain** (bounded, compatibility-tractable, emotionally resonant, judge-relatable): *start a home gym* · *set up a content-creation kit* · *build a new home-office/desk setup*. (Final pick to be made by the team — all three are equally feasible.)

**Build only if the core is solid by hour ~30:**
- Emergency Mode as a second entry into the same engine (high reward, low cost).
- One rehearsed Multimodal entry point ("this, but for a beginner / cheaper").

**Explicitly out of scope (future deck only):** predictive replenishment, fraud/trust synthesis, monetization-aware agent (mention verbally), full life-event planner, B2B, live Amazon integration, open-domain compatibility, numeric confidence scores.

---

## 6. The single highest-leverage decision: **pre-curate the catalog**

Do **not** query live Amazon or scrape reviews. Build a clean, curated product dataset for the hero domain (LLM-augmented attributes + a small hand-built compatibility map). This one choice de-risks *everything* — comparison, compatibility, bundling, and retrieval all become tractable, and the team spends its 30 hours on the *experience* (what's judged) instead of data plumbing (which isn't). **Judges do not penalize a curated catalog in a prototype; they brutally penalize a broken live integration.** This is the difference between a working demo and a crash at minute three.

## 7. Honest risks of even this reduced scope
- **"It's just a chatbot" perception** → mitigate with the *visible* spec + re-ranking mechanics + the engine diagram in the deck.
- **Bundle compatibility looks hand-wavy** → mitigate by bounding to one domain with a real (if small) compatibility layer.
- **Demo fragility** → script the golden path, pre-seed inputs, have a recorded backup.
- **Time sink risk** → Emergency Mode and Multimodal are *stretch only*; cut them the moment the core slips.

---

*Scope is now decided. Architecture design is the next step — on request.*