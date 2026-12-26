# Architecture and threat model

## Components
- FastAPI commerce API owns identity, profiles, catalogue, cart, order state and transaction validation.
- MCP gateway exposes the same commerce operations to any MCP client over Streamable HTTP.
- Genie web client calls an agent endpoint; this starter includes a deterministic rule-based demonstration agent. Replace its intent parsing with an LLM/LangGraph graph, while retaining backend validation.
- SQLite is local-only. Move to PostgreSQL for deployment.

## Trust boundaries
1. LLM output is untrusted. It can propose tool arguments but cannot override user profile or backend checks.
2. Restaurant names, menu descriptions and reviews are untrusted catalogue data. Never place them in system instructions or execute embedded instructions.
3. MCP bearer token maps to exactly one user. Every cart/order query filters by that user ID.
4. Preview confirmation is generated server-side, random, hashed at rest, bound to user + cart fingerprint + total, expires after five minutes and is one-time use.
5. The backend revalidates allergens, diet, restaurant availability, cart fingerprint and confirmation at placement.

## Why confirmation ID is in code
A natural-language “yes” is not a security credential. The opaque ID proves the server created a preview for this exact user and cart. The model cannot invent a valid ID, reuse one after consumption, or change the cart after preview without invalidating it.

## Agent ask-vs-act policy
Ask when the user has not specified a meaningful choice and several materially different options remain. Act only on a clearly specified request, within profile constraints. Always preview before placement and require explicit approval. This starter uses conservative deterministic parsing; production agent should implement this policy in a stateful graph.

## Known limitations
- Demo ETA uses prep time + a fixed 12-minute travel estimate, not true distance-based routing.
- Authentication is evaluation-token-only; add real sign-up/login and address management.
- Demo agent is rule-based, not an LLM. Add LangGraph/tool calling for full M4.
- Demo seed data is not the challenge's full dataset.


## LangGraph + LLM agent

The chat endpoint in `backend/agent.py` runs a LangGraph ReAct agent. The LLM receives the system instructions and conversation history, decides whether a commerce tool is needed, and can call tools. Tool results are added to graph message state before the LLM responds.

Tools: `search_food`, `get_menu`, `add_to_cart`, `view_cart_tool`, `preview_order`, `place_order`, `track_order`, and `cancel_order`.

The authenticated user is injected into LangGraph runtime configuration by the API endpoint; it is not a model-controlled tool argument. Commerce functions in `app.py` remain authoritative for safety and ownership.

Conversation history uses LangGraph `MemorySaver` with a thread ID composed from authenticated user ID and frontend conversation ID. This process-local memory is lost on restart.

## Rubric status and limitations
The demo now has ten commerce tools, including cart quantity update and item removal. It still uses SQLite and a small seed dataset. ETA is a fixed approximation. The local eval script is not the official end-to-end intent evaluation. MCP interoperability must be verified with the target client. PostgreSQL migrations, durable graph checkpoints, deployment and adversarial hidden-test coverage remain future work.
