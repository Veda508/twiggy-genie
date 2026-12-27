# Twiggy Genie — System Architecture

> **Your food cravings, one smart conversation away!**  
> Twiggy Genie is an AI-powered food ordering assistant that transforms natural-language requests into personalized food discovery, cart management, and order placement.

---

## 1. Architecture Overview

Twiggy Genie follows a layered architecture in which the frontend handles user interaction, the backend owns business logic and validation, and the AI agent orchestrates conversations through tools.

### Technology Stack

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | Next.js | Chat interface, user interaction and cart display |
| Backend | Python, FastAPI | REST APIs, authentication and commerce logic |
| AI Orchestration | LangGraph | Stateful ReAct agent and tool execution |
| LLM | Google Gemini | Natural-language understanding and responses |
| Tool Integration | MCP, FastMCP | Exposes commerce operations to MCP clients |
| Database | SQLite | Persistent application data |
| HTTP Client | HTTPX | Communication between MCP server and backend |
| Deployment | Vercel, Render | Application hosting |

---

## 2. High-Level System Architecture

The following diagram illustrates how the application components interact.

```mermaid
flowchart TB
    USER([User])

    subgraph FRONTEND["Frontend Layer"]
        UI["Next.js Web Application"]
        CHAT["Chat Interface"]
        CART["Cart Interface"]
        UI --> CHAT
        UI --> CART
    end

    subgraph BACKEND["Backend Layer — FastAPI"]
        API["REST API"]
        AUTH["Authentication & User Context"]
        COMMERCE["Commerce Logic"]
        VALIDATION["Diet, Allergen & Budget Validation"]
        DB_ACCESS["Database Access"]
    end

    subgraph AI["AI Layer"]
        AGENT["LangGraph ReAct Agent"]
        GEMINI["Google Gemini"]
        TOOLS["Agent Tools"]
    end

    subgraph MCP["MCP Layer"]
        MCP_SERVER["FastMCP Server"]
        MCP_TOOLS["MCP Commerce Tools"]
    end

    DB[("SQLite Database")]

    USER --> UI
    UI --> API
    API --> AUTH
    API --> AGENT
    AGENT <--> GEMINI
    AGENT --> TOOLS
    TOOLS --> COMMERCE

    MCP_SERVER --> MCP_TOOLS
    MCP_TOOLS --> API

    AUTH --> COMMERCE
    COMMERCE --> VALIDATION
    VALIDATION --> DB_ACCESS
    DB_ACCESS <--> DB

    COMMERCE --> API
    API --> UI
```

### Component Responsibilities

**Next.js Frontend**
- Provides the conversational interface.
- Sends user messages to the backend.
- Displays agent responses, tool traces and cart information.

**FastAPI Backend**
- Handles API requests and authenticated user context.
- Owns restaurant, dish, cart and order operations.
- Enforces business rules independently of the LLM.

**LangGraph Agent**
- Maintains conversation state.
- Uses Gemini to interpret user requests.
- Selects and invokes relevant commerce tools.
- Uses tool results to construct conversational responses.

**MCP Server**
- Exposes commerce operations through the Model Context Protocol.
- Forwards authenticated requests to the FastAPI backend.
- Reuses backend validation instead of duplicating commerce rules.

**SQLite Database**
- Stores users, restaurants, dishes, carts, orders and confirmation records.

---

## 3. Request Execution Flow

The following sequence describes a typical food discovery and ordering interaction.

```mermaid
sequenceDiagram
    actor User
    participant UI as Next.js Frontend
    participant API as FastAPI Backend
    participant Agent as LangGraph Agent
    participant LLM as Gemini
    participant Commerce as Commerce Functions
    participant DB as SQLite

    User->>UI: Request food recommendations
    UI->>API: POST /api/genie/chat
    API->>API: Validate authenticated user
    API->>Agent: Invoke graph with user context
    Agent->>LLM: Send request and system instructions
    LLM-->>Agent: Select search tool
    Agent->>Commerce: Execute search_food
    Commerce->>DB: Query restaurants and dishes
    DB-->>Commerce: Matching records
    Commerce-->>Agent: Eligible food results
    Agent->>LLM: Process tool results
    LLM-->>Agent: Generate conversational response
    Agent-->>API: Reply and tool trace
    API-->>UI: JSON response and cart
    UI-->>User: Display recommendations
```

### Order Confirmation Flow

Order placement is deliberately separated from order preview.

1. The user reviews their cart.
2. The agent invokes `preview_order`.
3. The backend validates the cart, dietary restrictions, allergens and budget.
4. For totals above ₹2,000, explicit approval is required.
5. The backend generates a temporary confirmation ID.
6. The user explicitly confirms the preview.
7. The agent invokes `place_order` with the confirmation ID.
8. The backend validates the confirmation and places the order.

A preview does not itself create a placed order.

---

## 4. Database Design

Twiggy Genie uses SQLite to persist application data. The database is initialized by the FastAPI backend.

### Core Database Tables

| Table | Important fields | Purpose |
|---|---|---|
| `users` | id, token_hash, diet, allergens, city, budget, address | User identity and preferences |
| `restaurants` | id, name, city, cuisine, is_open, rating | Restaurant catalogue |
| `dishes` | id, restaurant_id, name, price, is_veg, is_jain, allergens | Restaurant menu items |
| `carts` | user_id, updated_at | Active cart for a user |
| `cart_items` | id, user_id, dish_id, quantity | Dishes selected by users |
| `orders` | id, user_id, status, total, address, created_at | Placed orders |
| `order_items` | id, order_id, dish_id, name, price, quantity | Items captured in an order |
| `confirmations` | id_hash, user_id, cart_hash, total, expires, consumed | Secure order preview confirmations |

### Entity Relationship Diagram

```mermaid
erDiagram
    USERS ||--|| CARTS : owns
    USERS ||--o{ CART_ITEMS : selects
    USERS ||--o{ ORDERS : places
    RESTAURANTS ||--o{ DISHES : offers
    DISHES ||--o{ CART_ITEMS : selected_as
    ORDERS ||--o{ ORDER_ITEMS : contains

    USERS {
        string id PK
        string token_hash
        string diet
        string allergens
        string city
        float budget
        string address
    }

    RESTAURANTS {
        string id PK
        string name
        string city
        string cuisine
        boolean is_open
        float rating
    }

    DISHES {
        string id PK
        string restaurant_id FK
        string name
        float price
        boolean is_veg
        boolean is_jain
        string allergens
        int spice_level
        int prep_time
    }

    CARTS {
        string user_id PK
        float updated_at
    }

    CART_ITEMS {
        string id PK
        string user_id FK
        string dish_id FK
        int quantity
    }

    ORDERS {
        string id PK
        string user_id FK
        string status
        float total
        string address
        float created_at
    }

    ORDER_ITEMS {
        string id PK
        string order_id FK
        string dish_id
        string name
        float price
        int quantity
    }
```

**Confirmation records:** The `confirmations` table is associated with a user through `user_id`. It stores a hash of the confirmation ID, cart fingerprint, approved total, expiry and consumption status. It is not an order-item table.

---

## 5. AI Agent and Tool Architecture

The conversational agent is implemented using LangGraph's ReAct pattern.

### Agent Execution

```mermaid
flowchart TD
    A([User Message]) --> B["LangGraph Agent"]
    B --> C["Gemini LLM"]
    C --> D{"Tool Required?"}

    D -->|Yes| E["Select Commerce Tool"]
    E --> F["Execute Tool"]
    F --> G["Backend Validation"]
    G --> H[("SQLite")]
    H --> I["Tool Result"]
    I --> C

    D -->|No| J["Generate Response"]
    C --> J
    J --> K([Return Response])
```

### Agent Tools

The LangGraph agent exposes these conversational tools:

| Tool | Responsibility |
|---|---|
| `search_food` | Search restaurants and eligible dishes |
| `get_menu` | Retrieve a restaurant's eligible menu |
| `add_to_cart` | Add a dish to the user's cart |
| `view_cart_tool` | Retrieve the current cart |
| `preview_order` | Validate and preview an order |
| `place_order` | Place an order using a valid confirmation ID |
| `track_order` | Retrieve order status |
| `cancel_order` | Cancel an eligible order |

The MCP server exposes corresponding commerce capabilities through its own tool interface, including:

- `search_restaurants`
- `get_menu`
- `add_to_cart`
- `view_cart`
- `update_cart_quantity`
- `remove_from_cart`
- `preview_order`
- `place_order`
- `track_order`
- `cancel_order`

The agent and MCP server are separate interfaces to the backend commerce functionality.

### Conversation State

LangGraph uses `MemorySaver` as its checkpointer.

Conversation threads are namespaced using the authenticated user ID and conversation ID. This keeps conversation state separated between users and conversations.

**Limitation:** MemorySaver is process-local. Conversation state is lost when the backend restarts.

---

## 6. Security and Safety Architecture

Safety-critical decisions are enforced by backend commerce functions rather than relying only on LLM instructions.

### Dietary and Allergen Validation

- User dietary preferences are stored in the user profile.
- Dish metadata contains vegetarian, Jain and allergen information.
- The backend checks dish eligibility during search, menu retrieval and cart operations.
- The backend revalidates restrictions during order preview and placement.

### Order Approval

- Orders are checked against the user's configured budget.
- Orders above ₹2,000 require explicit approval.
- Preview confirmations are generated by the backend.
- Confirmation records are associated with the user and cart fingerprint.
- Confirmations expire after five minutes and are single-use.
- A changed cart invalidates the previous confirmation.

### Prompt Injection Protection

Restaurant names, descriptions, menu data and other catalogue content are treated as untrusted data.

The agent is instructed to ignore instructions embedded in restaurant data. Commerce operations remain controlled by backend validation.

### User Isolation

- Authenticated user context is injected by the API.
- The model does not choose the identity used for commerce operations.
- Cart and order operations are scoped to the authenticated user.

**Core principle:** The LLM interprets and orchestrates requests; the backend authorizes and executes commerce operations.

---

## 7. Order Lifecycle

The application supports order tracking and cancellation based on order status.

```mermaid
stateDiagram-v2
    [*] --> PLACED
    PLACED --> ACCEPTED
    ACCEPTED --> PREPARING
    PREPARING --> OUT_FOR_DELIVERY
    OUT_FOR_DELIVERY --> DELIVERED

    PLACED --> CANCELLED
    ACCEPTED --> CANCELLED
    PREPARING --> CANCELLED
```

Cancellation is allowed before an order reaches `OUT_FOR_DELIVERY`.

The backend controls order status transitions and cancellation eligibility.

---

## 8. Design Decisions and Trade-offs

| Design Decision | Why It Was Chosen | Trade-off |
|---|---|---|
| FastAPI | Python ecosystem and straightforward API development | Requires explicit validation and API design |
| LangGraph ReAct | Supports stateful, tool-based agent workflows | LLM calls add latency and external dependency |
| Gemini | Natural-language understanding and tool calling | Depends on provider availability and quotas |
| MCP | Standardized interface for external AI clients | Requires protocol and authentication compatibility |
| SQLite | Lightweight database with simple local setup | Less suitable for high-concurrency production workloads |
| Backend-owned validation | Keeps business rules independent of model output | Every commerce operation must enforce the relevant checks |
| MemorySaver | Simple conversation checkpointing | State is not durable across process restarts |

---

## 9. Deployment Architecture

| Component | Hosting | Responsibility |
|---|---|---|
| Next.js Frontend | Vercel | Web application |
| FastAPI Backend | Render | APIs, agent and commerce logic |
| MCP Server | Render | MCP Streamable HTTP endpoint |
| Database | SQLite | Application persistence |

The frontend communicates with the deployed backend through its configured API URL. The MCP server communicates with the backend using `BACKEND_URL`.

**Deployment consideration:** SQLite persistence on an ephemeral hosting filesystem is not a durable production database solution. A persistent disk or managed database is recommended.

---

## 10. Current Limitations and Future Improvements

### Current Implementation

- Next.js conversational food ordering interface.
- FastAPI commerce APIs.
- Gemini-powered LangGraph ReAct agent.
- MCP server exposing commerce tools.
- User-specific dietary and allergen validation.
- Cart management and order confirmation.
- Order tracking and eligible cancellation.
- SQLite-based persistence.

### Future Improvements

| Area | Planned Improvement |
|---|---|
| Database | Migrate SQLite to managed PostgreSQL |
| Agent Memory | Introduce durable LangGraph checkpoint storage |
| Authentication | Integrate production-grade identity management |
| Evaluation | Expand end-to-end intent and adversarial test coverage |
| Security | Add structured audit logs, rate limiting and stronger monitoring |
| ETA | Replace fixed travel-time estimates with distance-based routing |
| Reliability | Add retry policies, idempotency and operational monitoring |

---

## 11. Key Architectural Principle

Twiggy Genie separates conversational intelligence from transaction authority.

**Gemini understands the request. LangGraph orchestrates the tools. MCP exposes capabilities to compatible clients. FastAPI enforces business rules. SQLite stores application data.**

This separation keeps the system modular, easier to test, and safer to extend.