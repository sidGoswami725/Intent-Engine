# Context Engine

> An independent microservice that infers shopping intent from contextual signals using open-source LLMs.

```
Context Source  →  Intent Extraction  →  Structured Intent JSON
```

---

## What It Does

Users should not need to manually search for products. The Context Engine watches contextual signals — browser activity, calendar events — and infers what a user is likely to need, returning a structured JSON payload for downstream consumption.

**This service does NOT:**
- Generate carts
- Recommend products
- Handle checkout
- Manage a product catalog

It **only** produces `IntentResponse` JSON. The downstream team decides what to do with it.

---

## Output Schema

All sources return the **same schema** — no exceptions:

```json
{
  "source": "browser",
  "intent": "recipe",
  "entities": ["paneer", "butter", "cream"],
  "event_type": null,
  "people_count": null,
  "confidence": 0.95
}
```

| Field | Type | Description |
|---|---|---|
| `source` | `string` | `browser` \| `calendar` \| `gmail` \| `screenshot` … |
| `intent` | `string` | `recipe` \| `party` \| `travel` \| `groceries` \| `fitness` \| `entertainment` \| `unknown` |
| `entities` | `string[]` | Extracted product / ingredient names |
| `event_type` | `string \| null` | `birthday` \| `house_party` \| `trek` \| `movie_night` \| `wedding` \| `office_party` \| `other` |
| `people_count` | `int \| null` | Number of people involved (when extractable) |
| `confidence` | `float` | Model confidence in `[0.0, 1.0]` |

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                      FastAPI App                        │
│                                                         │
│  GET  /health          →  HealthResponse                │
│  POST /extract/browser →  IntentResponse                │
│  POST /extract/calendar→  IntentResponse                │
└────────────────┬────────────────────────────────────────┘
                 │
         context_service.py   ←── orchestrator
                 │
    ┌────────────┴────────────────┐
    │                             │
extraction/                    llm/
browser_extractor.py           base_provider.py   ← interface
calendar_extractor.py          ollama_provider.py ← Ollama server
    │                           qwen_provider.py  ← local weights
    │                           provider_factory.py
    │
    └───── prompt rendered ────→ provider.extract_intent(prompt)
                                        │
                               validation/
                               json_validator.py    ← parse + clean
                               schema_validator.py  ← coerce + validate
                                        │
                                  IntentResponse
```

### Layer Responsibilities

| Layer | File(s) | Rule |
|---|---|---|
| **Routes** | `routes/` | HTTP only — no business logic |
| **Context Service** | `services/context_service.py` | Orchestrates pipeline + retries |
| **Extractors** | `services/extraction/` | Build prompts from raw input |
| **LLM Providers** | `services/llm/` | All model code lives here only |
| **Validation** | `services/validation/` | Parse JSON, coerce, schema-check |
| **Prompts** | `prompts/` | External `.txt` files — never hardcoded |
| **Schemas** | `schemas/` | Pydantic request/response models |

---

## Directory Structure

```
context-engine/
│
├── api/
│   ├── app.py                          # FastAPI factory + lifespan
│   ├── routes/
│   │   ├── extract.py                  # POST /extract/browser
│   │   ├── calendar.py                 # POST /extract/calendar
│   │   └── health.py                   # GET  /health
│   ├── schemas/
│   │   ├── enums.py                    # ContextSource, ShoppingIntent, EventType
│   │   ├── request.py                  # BrowserContextRequest, CalendarContextRequest
│   │   └── response.py                 # IntentResponse, HealthResponse
│   ├── services/
│   │   ├── context_service.py          # Pipeline orchestrator
│   │   ├── extraction/
│   │   │   ├── browser_extractor.py    # Renders browser prompt
│   │   │   └── calendar_extractor.py   # Renders calendar prompt
│   │   ├── llm/
│   │   │   ├── base_provider.py        # Abstract interface
│   │   │   ├── ollama_provider.py      # Ollama HTTP provider
│   │   │   ├── qwen_provider.py        # Local HuggingFace provider
│   │   │   └── provider_factory.py     # Registry + singleton factory
│   │   └── validation/
│   │       ├── json_validator.py       # Multi-strategy JSON parser
│   │       └── schema_validator.py     # Pydantic coercion + validation
│   ├── prompts/
│   │   ├── system_prompt.txt
│   │   ├── browser_prompt.txt
│   │   └── calendar_prompt.txt
│   └── utils/
│       ├── config.py                   # Pydantic-settings singleton
│       ├── constants.py                # Paths, thresholds, literals
│       └── logger.py                   # structlog (JSON prod / console dev)
│
├── extension/
│   ├── manifest.json                   # Chrome Extension Manifest v3
│   ├── background.js                   # Service worker + API calls
│   ├── content.js                      # Tab context capture
│   ├── popup.js                        # Popup UI controller
│   └── popup.html                      # Popup UI
│
├── tests/
│   ├── test_browser.py                 # 16 tests: extractor, validator, pipeline
│   ├── test_calendar.py                # 8 tests: extractor, validator, pipeline
│   └── test_llm.py                     # 10 tests: factory, Ollama, contract
│
├── .env                                # Environment config
├── requirements.txt
├── Dockerfile
├── docker-compose.yml                  # Ollama + Context Engine
├── pytest.ini
└── README.md
```

---

## Quick Start

### Option A — Local (Ollama)

**Step 1: Install Ollama**
```bash
# macOS
brew install ollama

# or download from https://ollama.com
```

**Step 2: Pull a model**
```bash
ollama pull qwen3:8b
# Alternatives: llama3.2 | phi3 | mistral
```

**Step 3: Start Ollama server**
```bash
ollama serve
```

**Step 4: Set up Python environment**
```bash
cd context-engine
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

**Step 5: Configure environment**
```bash
# .env is already pre-configured for Ollama + qwen3:8b
# Edit .env to change model or provider
```

**Step 6: Start the API**
```bash
uvicorn api.app:app --reload --host 0.0.0.0 --port 8000
```

**Step 7: Verify**
```bash
curl http://localhost:8000/health
```

---

### Option B — Docker Compose (Recommended for teams)

```bash
docker compose up --build
```

This starts:
- **Ollama server** on port `11434` (pulls `qwen3:8b` automatically on first start)
- **Context Engine API** on port `8000`

Wait ~2 minutes for the model to download on first run.

---

### Option C — Qwen Local (No Ollama)

```bash
# Install additional deps
pip install torch transformers accelerate

# Update .env
LLM_PROVIDER=qwen
QWEN_MODEL_NAME=Qwen/Qwen3-8B-Instruct
QWEN_DEVICE=cpu    # or: cuda | mps

# Start
uvicorn api.app:app --reload
```

---

## API Reference

### `GET /health`

```bash
curl http://localhost:8000/health
```

```json
{
  "status": "healthy",
  "provider": "ollama",
  "model": "qwen3:8b"
}
```

---

### `POST /extract/browser`

**Request:**
```bash
curl -X POST http://localhost:8000/extract/browser \
  -H "Content-Type: application/json" \
  -d '{"title": "How To Make Paneer Butter Masala", "url": "https://www.youtube.com/watch?v=abc"}'
```

**Response:**
```json
{
  "source": "browser",
  "intent": "recipe",
  "entities": ["paneer", "butter", "cream", "tomatoes", "spices"],
  "event_type": null,
  "people_count": null,
  "confidence": 0.95
}
```

**More examples:**

| Page Title | Expected Intent | Sample Entities |
|---|---|---|
| `"Trek to Kedarnath - Complete Guide"` | `travel` | `["trekking shoes", "raincoat", "water bottle"]` |
| `"Best Home Workout Routine 2025"` | `fitness` | `["protein powder", "resistance bands"]` |
| `"Movie Night Setup Ideas"` | `entertainment` | `["popcorn", "nachos", "soft drinks"]` |
| `"Company Announcements - Q2"` | `unknown` | `[]` |

---

### `POST /extract/calendar`

**Request:**
```bash
curl -X POST http://localhost:8000/extract/calendar \
  -H "Content-Type: application/json" \
  -d '{"event_title": "Birthday Party", "event_description": "15 guests expected"}'
```

**Response:**
```json
{
  "source": "calendar",
  "intent": "party",
  "entities": [],
  "event_type": "birthday",
  "people_count": 15,
  "confidence": 0.92
}
```

**More examples:**

| Event Title | Description | Expected Intent | event_type |
|---|---|---|---|
| `"Anniversary Dinner"` | `"Just the two of us"` | `party` | `other` |
| `"Kedarnath Trek"` | `"5-day camping trip"` | `travel` | `trek` |
| `"Movie Night with Friends"` | `"8 people coming"` | `entertainment` | `movie_night` |
| `"Quarterly Review"` | `"Board meeting"` | `unknown` | `null` |

---

## Switching Models

Only `.env` needs to change — no code changes required.

```bash
# Use Llama instead of Qwen
OLLAMA_MODEL=llama3.2

# Use Phi
OLLAMA_MODEL=phi3

# Use Mistral
OLLAMA_MODEL=mistral
```

---

## Adding a New Context Source (e.g., Gmail)

1. Add `GMAIL = "gmail"` to `schemas/enums.py` → `ContextSource` *(already there)*
2. Create `services/extraction/gmail_extractor.py` with a `build_gmail_prompt()` function
3. Create `prompts/gmail_prompt.txt`
4. Add `extract_from_gmail()` to `services/context_service.py`
5. Create `api/routes/gmail.py` and register in `api/app.py`

**Output schema stays identical.** The downstream consumer sees no change.

---

## Adding a New LLM Provider (e.g., Phi local)

1. Create `services/llm/phi_provider.py` — subclass `BaseProvider`, implement `extract_intent()`
2. In `services/llm/provider_factory.py`, add: `"phi": PhiProvider`
3. Set `LLM_PROVIDER=phi` in `.env`

---

## Running Tests

```bash
source venv/bin/activate
pytest tests/ -v
```

```
34 passed in 0.30s
```

Tests are fully mocked — no Ollama server or GPU required.

---

## Browser Extension Setup

1. Open **Chrome** → `chrome://extensions/`
2. Enable **Developer Mode** (top-right toggle)
3. Click **Load unpacked**
4. Select the `extension/` directory
5. Ensure the Context Engine API is running on `http://localhost:8000`
6. Navigate to any cooking, event, or travel page — the extension auto-captures context

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | Active provider: `ollama` \| `qwen` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server address |
| `OLLAMA_MODEL` | `qwen3:8b` | Model tag to use |
| `QWEN_MODEL_NAME` | `Qwen/Qwen3-8B-Instruct` | HuggingFace model ID |
| `QWEN_DEVICE` | `cpu` | `cpu` \| `cuda` \| `mps` |
| `LLM_TEMPERATURE` | `0.1` | Inference temperature |
| `LLM_MAX_TOKENS` | `512` | Max output tokens |
| `LLM_MAX_RETRIES` | `3` | Retries on malformed JSON |
| `APP_ENV` | `development` | `development` \| `production` |
| `LOG_LEVEL` | `INFO` | Log verbosity |

---

## Model Behavior Contract

The model is instructed to:
- Return **pure JSON only** — no markdown, no prose
- Use **only valid enum values** for `intent`, `source`, `event_type`
- Include **all 6 required fields** in every response

The validation layer enforces this regardless:
1. **JSON parse** — strips markdown fences, extracts embedded JSON, removes control chars
2. **Retry** — up to `LLM_MAX_RETRIES` attempts on malformed output
3. **Enum coercion** — unknown values fall back to `unknown` / `null`
4. **Confidence floor** — confidence < 0.30 overrides intent to `unknown`
5. **Pydantic validation** — final schema check before the response is returned

---

## Interactive Docs

Once the server is running:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
