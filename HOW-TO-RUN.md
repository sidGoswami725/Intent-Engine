# How to Run — amazon-hackon-merged

Three processes needed: **Backend** (port 8000), **Context Engine** (port 8001), **Frontend** (any static server or just open index.html).

---

## 1. Backend

```bash
cd amazon-hackon-merged/backend

# First time only — install deps (Python 3.11+)
pip install -e ".[dev]"

# Copy .env (credentials + config already filled in)
# It starts with CATALOG_SOURCE=json — change to dynamo to use DynamoDB catalog

# Run the server
uvicorn app.api.main:app --reload --port 8000
```

The backend serves:
- `POST /intent` — free-text → bundle
- `POST /intent/context-signal` — magic link / calendar signal → bundle
- `POST /confirm` — confirm a bundle
- `GET  /me/profile` — derived PreferenceProfile for the active persona
- `GET  /me/orders` — order history for the active persona
- `POST /ambient/simulate` — ambient signal → bundle

**DynamoDB catalog** (optional, friend's data):
```
CATALOG_SOURCE=dynamo  # in .env
```

**DynamoDB identity** (optional, uses seed JSON by default):
```
IDENTITY_SOURCE=dynamo  # in .env — needs DYNAMODB_USERS_TABLE and DYNAMODB_ORDERS_TABLE
```

---

## 2. Context Engine (magic link + calendar)

```bash
cd amazon-hackon-merged/context-engine

# First time only
pip install -r requirements.txt
# Ollama must be running: ollama run qwen3:8b

# Run
uvicorn api.app:app --reload --port 8001
```

The context engine serves:
- `POST /extract/link` — URL → structured intent (intent, entities, event_type)
- `GET  /extract/calendar/upcoming` — Google Calendar events → shopping predictions

**Google Calendar** — `credentials.json` must be present (OAuth2 desktop app key).
On first run it opens a browser to authorize; `token.json` is saved for future runs.

If the context engine is not running, magic link and calendar features fall back
to a plain-text intent call against the main backend — the app degrades gracefully.

---

## 3. Frontend

Open in browser:

```
frontend/index.html?fixtures=0&api=http://localhost:8000&context_api=http://localhost:8001
```

**Query params:**
| Param | Default | Description |
|-------|---------|-------------|
| `fixtures` | `0` | Set to `1` for demo fixture mode (no backend needed) |
| `api` | `http://localhost:8000` | Backend URL |
| `context_api` | `http://localhost:8001` | Context Engine URL |

**Personas (top-bar buttons):**
| Label | user_id | Profile |
|-------|---------|---------|
| Guest | (none) | Anonymous / cold-start |
| A | user_a | Alex — Premium, Apple / Logitech affinity |
| B | user_b | Blake — Budget, low-price focus |
| C | user_c | Charlie — New user, no history |

Switching persona re-runs the last intent with the new profile automatically.

---

## What's merged

| Feature | Source |
|---------|--------|
| Free-text cart creation | mine |
| Magic link (URL → bundle) | mine |
| Calendar sync → shopping prediction | mine |
| Context engine microservice | mine |
| DynamoDB catalog data | friend |
| User identity + order history seed | friend |
| P1-P5 personalization pipeline | friend |
| Persona switcher (A/B/C/Guest) | friend |
| `catalog_index` O(1) retrieval | mine |
| Semantic index (Titan embeddings) | friend |
| Session store (DynamoDB) | mine |
