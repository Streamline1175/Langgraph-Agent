# LangGraph Agentic Runtime

A working local build of a **FastAPI + LangGraph** agent backend with a **React Native (Web)** chat console. It demonstrates the three pillars from the requirements:

1. **Agentic Workflow Strategy** — three composable patterns built from the same fundamental block, selectable per turn from the UI.
2. **Multi-Frontier Model Strategy** — every model is reached through the **OpenAI-compatible interface**, so an AI HWY / OpenAI / LiteLLM gateway fronts any frontier model via config only.
3. **Multi-Source Business Context** — a RAG layer categorized by business source (**Jira, CRM, repositories**) exposed to agents as tools.

The whole stack runs **with zero API keys**: a deterministic mock model emits real tool calls, so the graphs, streaming protocol and UI all function offline. Add a key and the same graphs run on live frontier models.

**Guides:** [docs/SETUP.md](docs/SETUP.md) (clone → running) · [docs/INTEGRATION.md](docs/INTEGRATION.md) (model gateways, replacing an existing chatbot, BYOT tools) · [docs/UI_KIT.md](docs/UI_KIT.md) (internal design system from JFrog Artifactory)

---

## Quick start

```bash
# 1. backend (Python 3.11+)
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 2. frontend (Node 18+) — separate terminal
cd frontend
npm install
npm run dev          # http://localhost:5173 (proxies API/WS to :8000)
```

Or both at once: `./scripts/dev.sh`

**Single-process option:** `cd frontend && npm run build`, then start the backend — the built UI is served at http://localhost:8000/.

**Run the tests:** `cd backend && python -m pytest tests/ -v` (11 end-to-end tests, no key required).

**Enable live models:** copy `backend/.env.example` to `backend/.env` and set `OPENAI_API_KEY` (and `OPENAI_BASE_URL` for a gateway like AI HWY).

Try in the UI:
- *“Which customer renewal is at risk, and what is 15% of their ARR?”*
- *“What’s the status of the checkout latency ticket?”* → then follow up: *“what code change would fix it?”* (same thread, continuous turns)
- Switch to **Supervisor (A2A)** or **Reflection** and ask the same question to compare patterns.

---

## Architecture

```
┌─────────────────────────────┐        WebSocket /ws/chat (streaming events)
│  React Native Web console  │ ◄────────────────────────────────┐
│  (Vite + react-native-web) │        REST /api/* (health,      │
└─────────────────────────────┘        history, sync chat)      │
                                                                 │
┌────────────────────────────────────────────────────────────────┴──┐
│ FastAPI (backend/app)                                             │
│                                                                   │
│  api/routes.py      typed event stream: token · ai_message ·      │
│                     tool_start · tool_end · done · error          │
│                                                                   │
│  agents/            LangGraph patterns + MemorySaver checkpointer │
│   ├── react_agent   the fundamental block: model ⇄ tools loop     │
│   ├── supervisor    A2A: handoff tools → research/analyst agents  │
│   └── reflection    generate → critique → refine loop             │
│                                                                   │
│  models/registry    role → model via the OpenAI interface         │
│                     (supervisor/worker/critic/fast; mock fallback)│
│                                                                   │
│  tools/ + rag/      calculator, time, business_context_search     │
│                     over a BM25 store seeded with jira/crm/repo   │
└───────────────────────────────────────────────────────────────────┘
```

### 1. Agent patterns (`backend/app/agents/`)

| Pattern | Shape | Use it for |
|---|---|---|
| **ReAct** | one agent loops model ⇄ tools until it answers | direct questions, the building block |
| **Supervisor (A2A)** | a supervisor model delegates tasks to specialist sub-agents (research = RAG tools, analyst = math) via *handoff tools*; each specialist is a full ReAct subgraph with fresh context, exchanging only task/result messages | decomposable requests spanning skills |
| **Reflection** | draft (with tools) → critic reviews → refine, until `APPROVED` or round budget | iterating on complex questions/scenarios |

The A2A contract is deliberately transport-agnostic: a specialist is invoked inside a handoff tool with a task string and returns a result string. Swapping the local subgraph call for a remote agent endpoint (A2A/ACP service) changes nothing else in the system — and the **Copilot specialist** proves it: `transfer_to_copilot` delegates to the GitHub Copilot CLI agent running out-of-process (see below).

**Continuous turn-based conversation** comes from LangGraph checkpointing: every request carries a `thread_id`; a shared `MemorySaver` restores that thread's messages before each turn (swap in `SqliteSaver`/`PostgresSaver` for durability across restarts). Threads survive pattern switches — you can draft with ReAct, then interrogate the same thread with the supervisor.

### 2. Multi-frontier models (`backend/app/models/registry.py`)

Models are requested **by role**, not by provider: `supervisor`, `worker`, `critic`, `fast`. Each role maps to a model id via env vars, and all of them are constructed through `ChatOpenAI` — i.e. the OpenAI wire interface. Point `OPENAI_BASE_URL` at AI HWY (or any OpenAI-compatible gateway) and mix frontier models freely:

```env
OPENAI_BASE_URL=https://your-ai-hwy-gateway/v1
MODEL_SUPERVISOR=anthropic/claude-sonnet-4-5   # orchestration
MODEL_WORKER=openai/gpt-4o-mini                # tool-running specialists
MODEL_CRITIC=anthropic/claude-opus-4-8         # reflection reviews
```

No key → `MockFrontierModel`, a keyword-driven stand-in that emits genuine tool calls so every loop, event and UI state is exercised offline.

### 3. Multi-source business context (`backend/app/rag/`)

`BusinessContextStore` is an in-memory BM25 index **partitioned by business category** — `jira`, `crm`, `repositories` — seeded with realistic sample documents that cross-reference each other (a CRM renewal risk points at Jira tickets, which point at repo modules). Agents access it through two tools:

- `business_context_search(query, category)` — scoped or `"all"` retrieval
- `list_business_categories()`

The store's surface (`add` / `search` / `categories`) is the swap point for a real vector DB (pgvector, Chroma) or live connectors (Jira REST, CRM APIs, git hosting) — no agent changes required.

### 3b. GitHub Copilot CLI specialist (`tools/copilot.py`)

If the [Copilot CLI](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-programmatic-reference) is installed and authenticated (enterprise licenses included), the runtime gains a code-aware agent with real repository access:

- **ReAct pattern** → `copilot_coding_agent(task)` tool
- **Supervisor pattern** → `transfer_to_copilot` A2A handoff

Each call runs one non-interactive session (`copilot -p "<task>" --allow-all-tools`) and returns its output. Configure via `.env`: `COPILOT_CLI_PATH`, `COPILOT_MODEL` (per-task model override), `COPILOT_WORKING_DIR` (which repo it operates in), `COPILOT_TIMEOUT_SECONDS`. Without the binary the tools degrade to an instructive message — the zero-dependency build is unaffected.

Notes for internal deployment: tasks are self-contained strings (Copilot never sees the chat history); `--allow-all-tools` gives the session full tool access inside its working directory, so point `COPILOT_WORKING_DIR` at the specific repo it should touch. For deeper integration (streaming, session reuse, custom tools inside Copilot), the [Copilot SDK](https://github.com/github/copilot-sdk) is the production path — it slots behind the same `run_copilot()` seam.

### 4. UI ↔ agent protocol (`backend/app/api/routes.py`, `frontend/src/api.js`)

One WebSocket, typed JSON frames:

```
client → { type:"chat", thread_id, pattern, message }
server → { type:"accepted" }
         { type:"token",      run_id, node, content }        # live model output
         { type:"ai_message", run_id, node, message }        # completed AI turn (incl. tool_calls)
         { type:"tool_start", run_id, node, name, args }
         { type:"tool_end",   run_id, node, name, output }
         { type:"done",       thread_id, messages[] }        # authoritative history
         { type:"error",      message }
```

`node` attributes every event to a graph node (`supervisor`, `research`, `critique`, …) so the UI badges which agent is acting. The frontend is written against React Native primitives (`View`, `Text`, `Pressable`, …) via `react-native-web`, so the same components port to a native RN app — only the transport base URL changes.

REST endpoints for integrations: `GET /api/health`, `GET /api/patterns`, `GET /api/threads/{id}/messages`, `POST /api/chat` (synchronous).

---

## Project layout

```
backend/
  app/
    main.py            # FastAPI entrypoint (serves built UI if present)
    config.py          # env-driven settings
    api/routes.py      # REST + WebSocket streaming
    api/schemas.py     # wire formats
    agents/            # react_agent · supervisor · reflection · registry
    models/registry.py # multi-frontier model strategy
    tools/             # basic tools + RAG tools
    rag/               # BM25 store + seeded jira/crm/repo docs
  tests/               # 11 end-to-end tests (mock model, stub copilot)
frontend/
  src/                 # React Native Web console (Vite)
  src/ui-kit/          # @ui-kit swap point for an internal design system
docs/                  # SETUP, INTEGRATION, UI_KIT guides
scripts/dev.sh         # run both servers
```

## Extending

- **New tool**: add a `@tool` function, include it in `DEFAULT_TOOLS` or a specialist's tool list.
- **New specialist agent**: one `_build_specialist(...)` call plus a `transfer_to_*` handoff tool in `supervisor.py`.
- **New pattern**: build a `StateGraph` over `AgentState`, register it in `agents/registry.py` — it appears in the UI automatically.
- **Real ingestion**: replace `rag/seed_data.py` with connectors that emit `Document(category=...)` rows.
