# Intent Engine

> Reimagining urgent shopping — from **product search** to **intent fulfillment**.

**Intent Engine** turns a high-level goal ("I'm planning a weekend camping trip", "set up my home office") into a complete, purchase-ready product **bundle** — automatically. Instead of asking users to search, filter, compare, and validate dozens of products, the system understands *what they're trying to accomplish* and assembles the whole cart for them, with a full explanation of why each item was chosen.

Built for **HackOn with Amazon** (theme: *Amazon Now – Reimagining Urgent Shopping*) by team **Dall-eminators**.

---

## The Problem

Online commerce has optimized *delivery* speed but not *decision* speed. Shoppers still spend significant time translating a need into a set of purchasing decisions. Nearly **70% of shopping carts are abandoned** before purchase, with information overload and decision fatigue among the leading causes. The gap between *recognizing a need* and *confidently fulfilling it* keeps widening as catalogs grow.

## The Approach

Most AI shopping assistants use generative AI to *make* purchasing decisions — which makes them hard to audit and reproduce. Intent Engine takes the opposite stance:

> **AI is used only for intent understanding and explanation. Product selection, compatibility validation, personalization, and budget optimization are fully deterministic, auditable, and reproducible.**

The core innovation is a unified **IntentSpec** architecture that acquires intent from multiple sources and runs it through a deterministic pipeline:

```
Multi-source intent acquisition
   → Semantic retrieval
   → Deterministic ranking
   → Constraint validation
   → Budget optimization
   → Explainable DecisionTrace
```

---

## Key Features

- **Multi-Source Intent Acquisition** — understands needs from natural language, web content (magic links), and Google Calendar events, not just search queries.
- **Intent-to-Bundle Generation** — decomposes a goal into required product categories and assembles a complete, purchase-ready bundle.
- **Deterministic Decision Engine** — compatibility checks, budget optimization, availability filters, and weighted multi-factor scoring ensure reliable, explainable selection.
- **Personalized & Explainable** — adapts to purchase history via transparent statistical preference profiles, and returns a full **DecisionTrace** explaining every choice.
- **Graceful degradation** — if the Context Engine is offline, magic-link and calendar features fall back to a plain-text intent call.

---

## Architecture

Three independent, horizontally scalable services:

| Service | Port | Responsibility |
|---------|------|----------------|
| **Backend** | `8000` | Intent → bundle. Retrieval, ranking, constraint validation, budget optimization, personalization. |
| **Context Engine** | `8001` | Intent acquisition from links and Google Calendar. |
| **Frontend** | static | Intent capture, bundle visualization, DecisionTrace exploration. |

### Tech Stack

| Layer | Technology |
|-------|------------|
| Frontend | React 18, Tailwind CSS |
| Backend | FastAPI, Python 3.13, Pydantic |
| AI Layer | Amazon Bedrock (Nova Micro, Nova Lite) |
| Embeddings | Amazon Titan Text Embeddings v2 |
| Data Storage | Amazon DynamoDB |
| Retrieval | Vector embeddings, semantic search, candidate pooling |
| Personalization | Statistical preference profiles (no AI bias in selection) |
| Context Engine | FastAPI microservice, Google Calendar API, web-scraping pipeline |
| Infrastructure | AWS (DynamoDB, Bedrock APIs), stateless services behind load balancers |

### Core Algorithms

| # | Algorithm | Complexity |
|---|-----------|------------|
| 1 | Intent extraction & dynamic decomposition (templates + LLM for novel intents) | `O(1)` per request |
| 2 | Semantic candidate retrieval (Titan embeddings, Top-K) | `O(k·d)` |
| 3 | Deterministic multi-factor ranking (rating, price fit, delivery, popularity, relevance, personalization) | `O(n)` per slot |
| 4 | Constraint & compatibility validation (connector, wattage, dietary, availability) | `O(n·f)` |
| 5 | Greedy budget optimization | `O(s²·n)` |
| 6 | Preference profile derivation (brand/category/subcategory affinity, spend range) | `O(m·log m)` |
| 7 | Deterministic personalized recommendations (no LLM) | `O(n·log n)` |

For returning users with no matching template, products in the preferred category are ranked by:

```
Score = (Rating / 5) + (0.5 × Subcategory Affinity) + (0.2 × Price Fit)
```

---

## Getting Started

Three processes: **Backend** (`8000`), **Context Engine** (`8001`), and the **Frontend** (any static server).

### 1. Backend

```bash
cd backend
pip install -e ".[dev]"          # first time only, Python 3.11+
cp .env.example .env             # fill in AWS / Bedrock credentials
uvicorn app.api.main:app --reload --port 8000
```

Catalog defaults to local JSON (`CATALOG_SOURCE=json`); set `CATALOG_SOURCE=dynamo` to use DynamoDB.

**Endpoints**

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/intent` | Free text → bundle |
| `POST` | `/intent/context-signal` | Magic link / calendar signal → bundle |
| `POST` | `/confirm` | Confirm a bundle |
| `GET`  | `/me/profile` | Derived preference profile for active persona |
| `GET`  | `/me/orders` | Order history for active persona |
| `POST` | `/ambient/simulate` | Ambient signal → bundle |

### 2. Context Engine

```bash
cd context-engine
pip install -r requirements.txt
ollama run qwen3:8b              # local LLM must be running
uvicorn api.app:app --reload --port 8001
```

**Endpoints**

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/extract/link` | URL → structured intent |
| `GET`  | `/extract/calendar/upcoming` | Calendar events → shopping predictions |

Google Calendar requires `credentials.json` (OAuth2 desktop key). First run opens a browser to authorize and saves `token.json`.

### 3. Frontend

Open in a browser:

```
frontend/index.html?fixtures=0&api=http://localhost:8000&context_api=http://localhost:8001
```

| Param | Default | Description |
|-------|---------|-------------|
| `fixtures` | `0` | `1` = demo fixture mode (no backend needed) |
| `api` | `http://localhost:8000` | Backend URL |
| `context_api` | `http://localhost:8001` | Context Engine URL |

**Personas** (top-bar buttons): `Guest` (cold-start), `A` — Alex (premium, Apple/Logitech), `B` — Blake (budget), `C` — Charlie (new user). Switching persona re-runs the last intent with the new profile.

---

## Project Structure

```
intent-engine/
├── backend/            # FastAPI decision engine
│   └── app/
│       ├── ai/         # Bedrock intent extraction & explanation
│       ├── retrieval/  # Semantic search & candidate pooling
│       ├── engine/     # Ranking, validation, budget optimization
│       ├── identity/   # Preference profiles & personalization
│       ├── catalog/    # Product catalog & embeddings
│       └── api/        # HTTP layer
├── context-engine/     # FastAPI microservice — links & calendar
│   ├── api/            # Routes, services, prompts, schemas
│   └── extension/      # Browser extension (context capture)
└── frontend/           # React + Tailwind UI
```

> **Note:** Configuration files (`.env`, `credentials.json`, `token.json`) and the large generated `embeddings.json` are gitignored. Copy `.env.example` and provide your own AWS/Bedrock credentials, then regenerate embeddings locally.

---

## Scaling Strategy

Services are isolated so intent acquisition, context processing, retrieval, personalization, and fulfillment scale independently. Catalog embeddings are precomputed and cached; query embeddings use LRU caching to cut inference cost and latency. Stateless FastAPI services replicate horizontally behind load balancers, and DynamoDB provides distributed storage. At larger scale, the retrieval layer can migrate from in-memory indexes to a dedicated vector database — without changing the deterministic decision engine.

## Future Vision

Intent Engine is designed to evolve from a commerce assistant into a **universal intent-fulfillment platform**. Because the engine operates on structured *intents* rather than product keywords, it is domain-agnostic and can extend to Travel & Hospitality, Healthcare & Wellness, Education, and Enterprise Procurement.

| Horizon | Milestone |
|---------|-----------|
| 0–3 months | Browser-extension support, richer calendar integrations, broader catalog coverage |
| 3–6 months | Production-scale vector retrieval, advanced personalization, real-time recommendations |
| 6–12 months | Proactive fulfillment from ambient signals and multi-platform integrations |

---

## Team — Dall-eminators
Nishant and Siddharth
International Institute of Information Technology (IIIT), Bangalore.
