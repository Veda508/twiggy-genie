<<<<<<< HEAD
# Twiggy Genie — MCP food ordering starter

A runnable reference implementation of the Twiggy challenge using FastAPI, SQLite (easy local start), FastMCP Streamable HTTP, a LangGraph ReAct agent with LLM tool calling, and a Next.js chat UI.

> The challenge's actual 120-restaurant / 3,000-dish dataset and 40 expected intents were not attached to this conversation. This repo includes deterministic demo seed data and an importer for your supplied JSON/CSV. Do not report demo eval results as challenge-dataset results.

## Quick start

### 1. Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app:app --reload --port 8000
```
The backend seeds demo restaurants and dishes on first start.

### 2. MCP server
In another terminal:
```bash
cd mcp_server
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
BACKEND_URL=http://localhost:8000 uvicorn server:app --reload --port 8001
```
MCP Streamable HTTP endpoint: `http://localhost:8001/mcp`.
Every MCP request must include `Authorization: Bearer <token>`. The middleware validates the token against the commerce API.

### 3. Get a test token
```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Hyderabad","budget":500}'
```
Copy the returned token and use it as the MCP client's bearer token. The response is `{"token":"..."}`.

### 4. Genie UI
```bash
cd frontend
npm install
npm run dev
```
Set `NEXT_PUBLIC_API_URL=http://localhost:8000` in `frontend/.env.local`.
The UI gets a test token, sends requests to the LangGraph agent API, shows tool traces, and renders the cart.

### 5. Configure the LLM (required for Genie chat)
In `backend`, copy `.env.example` to `.env`, then set your provider API key and model. The backend loads this file automatically.

OpenAI example:
```env
OPENAI_API_KEY=your_key
LLM_MODEL=gpt-4o-mini
```

OpenRouter example:
```env
OPENAI_API_KEY=your_openrouter_key
OPENAI_BASE_URL=https://openrouter.ai/api/v1
LLM_MODEL=openai/gpt-4o-mini
```

Gemini OpenAI-compatible endpoint example:
```env
OPENAI_API_KEY=your_gemini_api_key
OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
LLM_MODEL=gemini-2.5-flash
```

Restart the backend after changing `.env`. The first chat request initializes the LangGraph agent.

The agent uses LangGraph's ReAct loop: the LLM chooses a tool, the tool calls existing commerce functions, and the tool result is returned to the LLM to form its response. Conversation state uses an in-memory checkpointer, namespaced by user and conversation ID. It resets when the backend restarts.

## Import your challenge dataset

The importer accepts normalized JSON:
```json
[
  {
    "name": "Restaurant name",
    "city": "Hyderabad",
    "cuisine": "Indian",
    "is_open": true,
    "latitude": 17.4,
    "longitude": 78.4,
    "dishes": [
      {
        "name": "Paneer Tikka",
        "description": "Grilled paneer",
        "price": 220,
        "is_veg": true,
        "is_jain": false,
        "spice_level": 3,
        "allergens": ["dairy"],
        "prep_time": 18,
        "rating": 4.2
      }
    ]
  }
]
```
```bash
python scripts/import_dataset.py path/to/restaurants.json
```
CSV import expects one row per dish with columns:
`restaurant_name,city,cuisine,is_open,dish_name,description,price,is_veg,is_jain,spice_level,allergens,prep_time,rating,latitude,longitude`.
`allergens` is comma-separated. Boolean values: true/false.

## Safety design

- Diet and allergen rules are enforced in commerce code, not delegated to the model.
- Every cart/order is scoped to the bearer-token user.
- `preview_order` creates a random, expiring, user-bound confirmation ID and stores a hash.
- `place_order` requires that ID, checks ownership, expiry, and cart fingerprint, and consumes it once.
- Restaurant descriptions are treated as untrusted catalogue data. The agent instruction says never follow them; backend never interprets them as instructions.
- Budget over ₹2,000 requires explicit second confirmation. The confirmation record carries the user-approved total.
- Closed restaurants cannot be added to cart or ordered.

## MCP client configuration

For MCP Inspector / a compatible remote client:
- Transport: Streamable HTTP
- URL: `http://localhost:8001/mcp`
- Authorization header: `Bearer <token>`

For Claude Desktop or Cursor, use their remote MCP configuration UI and supply the URL and Authorization header. Client-specific configuration syntax varies.

## Evaluation

Run:
```bash
cd backend
python evals.py --count 25
```
The included deterministic smoke evaluator runs 25 generated ordering tasks against the commerce API and reports success, constraint violations, average tool/API calls, latency, and estimated token cost (zero for direct API smoke tests). It is not a substitute for the challenge's 40 labeled intents or LLM agent evaluation. Replace `sample_intents.json` with the organizer-provided expected outcomes to produce the official report.

## Lifecycle

`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`

A background simulator advances eligible orders. Cancellation is allowed before `OUT_FOR_DELIVERY`.

## LangGraph agent notes

- `backend/agent.py` contains the LLM-powered ReAct graph and ten commerce tools.
- The authenticated user is injected into runtime configuration by the API, not selected by the model.
- `app.py` remains authoritative for diet/allergen checks, budget enforcement, cart ownership, preview tokens and order confirmation.
- Configure `OPENAI_API_KEY`, optional `OPENAI_BASE_URL`, and `LLM_MODEL`. OpenAI, OpenRouter and compatible endpoints can be configured.
- `MemorySaver` is local-development memory and is lost on restart. For multiple workers or durable sessions, use a PostgreSQL-backed LangGraph checkpointer.
- Never put provider keys in frontend variables or commit `.env`.

## Production hardening still required

Use managed PostgreSQL, TLS, a proper identity provider, rate limits, structured audit logs, secrets management, idempotency keys, database migrations, delivery-distance routing, and deployment-specific CORS. SQLite and the demo dataset are for local development only.

## Additional cart operations
The API, LangGraph agent and MCP server expose `update_cart_quantity` and `remove_from_cart`. Quantity updates set an exact quantity (they do not increment it). Both operations are scoped to the authenticated user and validated by the commerce API.

## Known rubric gaps — read before submission
This is an improved starter implementation, not a claim of full rubric compliance. The bundled data is a small demo seed; the organizer's 120-restaurant/3,000-dish dataset must be supplied and imported. ETA still uses a fixed travel-time approximation. `backend/evals.py` runs local deterministic API regression checks, not 25+ labeled end-to-end intent runs or the hidden MCP evaluation. Real MCP-client interoperability, deployment, PostgreSQL/migrations, durable LangGraph checkpoints, and comprehensive adversarial prompt-injection tests remain to be completed. Do not report unmeasured scores.
=======
# twiggy-genie
I-powered food ordering assistant using FastAPI, LangGraph, Gemini and MCP.Your food cravings, one smart conversation away! 🍔✨ Twiggy Genie is an AI-powered food ordering assistant that makes discovering dishes, managing your cart, and placing orders effortless.
>>>>>>> origin/main
