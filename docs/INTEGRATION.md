# Integration Guide

How to connect this runtime to your model infrastructure, your existing
chatbot clients, and your own tools. Each section is independent.

---

## 1. Model providers (multi-frontier strategy)

All models are requested **by role** from `backend/app/models/registry.py`:
`supervisor`, `worker`, `critic`, `fast`. Each role maps to a model id via
env vars, so different frontier models can serve different parts of one graph.

### 1a. OpenAI-compatible gateway (zero code — preferred)

If your model access goes through a service exposing `/v1/chat/completions`
(OpenAI, AI HWY, LiteLLM, OpenRouter, GitHub Models, most internal gateways
— including ones fronting Vertex AI and Bedrock):

```env
OPENAI_BASE_URL=https://your-gateway/v1
OPENAI_API_KEY=<token your gateway expects>
MODEL_SUPERVISOR=<model id your gateway routes on>
MODEL_WORKER=...
```

The gateway must support three things for agentic use:

1. **Tool/function calling passthrough** (hard requirement — the agent loop
   sends tool schemas and needs structured tool-call responses back)
2. **Streaming** (optional — without it the UI receives whole messages
   instead of tokens, which is exactly how the mock model behaves)
3. **Per-request model selection** (needed for the role-based strategy)

> **GitHub Models** works out of the box for prototyping:
> `OPENAI_BASE_URL=https://models.github.ai/inference` with a GitHub PAT as
> the key. Rate limits make it a dev tool, not a production plane.

### 1b. Direct provider adapters (small code)

If you must hit a cloud provider natively, add a branch to `get_model()` in
`models/registry.py` — it is the **only** file that changes, because every
graph and tool depends on LangChain's `BaseChatModel` interface:

```python
# Vertex AI (pip install langchain-google-vertexai)
from langchain_google_vertexai import ChatVertexAI
return ChatVertexAI(model=model_id, project=..., location=..., temperature=...)

# Bedrock (pip install langchain-aws)
from langchain_aws import ChatBedrockConverse
return ChatBedrockConverse(model=model_id, region_name=...)
```

A convenient convention: prefix model ids (`vertex:gemini-2.5-pro`,
`bedrock:anthropic.claude-sonnet-4-5`) and dispatch on the prefix — this lets
you mix clouds per role. Auth follows each cloud's standard chain (ADC for
GCP, boto3 credentials for AWS).

### 1c. Bespoke internal API (custom adapter)

If your internal service speaks its own format (e.g. wrapping
`generateContent`), implement a `BaseChatModel` subclass with `_generate` and
`bind_tools` — `MockFrontierModel` in `models/registry.py` is a minimal
worked example of exactly this shape (~100 lines). Register it as another
branch in `get_model()`.

---

## 2. Replacing an existing turn-based chatbot

A `generateContent`-style chatbot (history in → one model call → reply out)
maps onto this runtime as follows:

| Existing concern | Replaced by |
|---|---|
| per-turn model call | a LangGraph run (may include tool calls, sub-agents) |
| client/session-store history | server-side threads via checkpointer + `thread_id` |
| response text | `answer` field / final `ai` message |

**Phase 1 — drop-in, no client changes beyond the URL:** point the existing
UI at the synchronous endpoint:

```
POST /api/chat
{"message": "...", "thread_id": "<any stable id per conversation>",
 "pattern": "react"}
→ {"answer": "...", "messages": [...], "thread_id": "..."}
```

**Phase 2 — streaming + agent visibility:** switch to the WebSocket protocol
(`/ws/chat`). Full frame reference:

```
client → {type:"chat", thread_id, pattern, message}
server → {type:"accepted"}
         {type:"token",      run_id, node, content}     # live tokens
         {type:"ai_message", run_id, node, message}     # completed AI turn
         {type:"tool_start", run_id, node, name, args}
         {type:"tool_end",   run_id, node, name, output}
         {type:"done",       thread_id, messages[]}     # authoritative history
         {type:"error",      message}
```

`node` names the graph node acting (`supervisor`, `research`, `critique`, …)
so clients can badge which agent is working. `frontend/src/api.js` +
`App.jsx`'s `onEvent` reducer are a reference client implementation.

### Persistence

`MemorySaver` keeps threads in process memory. For durability across
restarts, swap one line in `agents/registry.py`:

```python
# pip install langgraph-checkpoint-sqlite  (or -postgres)
from langgraph.checkpoint.sqlite import SqliteSaver
checkpointer = SqliteSaver.from_conn_string("threads.db")
```

---

## 3. Bring your own tools (BYOT)

Any function becomes an agent tool — the schema the model sees is derived
from the signature + docstring:

```python
# backend/app/tools/mytool.py
from langchain_core.tools import tool

@tool
def jira_create_ticket(title: str, description: str, priority: str = "P3") -> str:
    """Create a Jira ticket and return its key.

    Use when the user asks to file, log or track an issue.
    """
    ...  # call your Jira API
    return "PROJ-201"
```

Then register it where you want it available:

- **ReAct + reflection patterns:** append to `DEFAULT_TOOLS` in
  `agents/react_agent.py`
- **A specific supervisor specialist:** add to that specialist's tool list in
  `agents/supervisor.py`
- **A new specialist entirely:** one `_build_specialist(...)` + one
  `transfer_to_<name>` handoff tool in `supervisor.py`

Rules of thumb: docstrings are prompts — say *when* to use the tool; return
strings (or JSON-dumped strings); raise nothing — return error text so the
model can react (see `tools/copilot.py` for the graceful-degradation
pattern).

### Out-of-process / remote agents (A2A)

The supervisor's handoff contract is a task string in, result string out.
`transfer_to_copilot` (GitHub Copilot CLI) is the reference implementation of
delegating to an agent that isn't a local subgraph — wrap any remote agent
endpoint (A2A/ACP service, another team's bot) the same way.

### RAG sources

`rag/store.py` exposes `add / search / categories`. To go from seed data to
live sources, replace `rag/seed_data.py` with ingestion that emits
`Document(category="jira" | "crm" | "repositories" | <new>, ...)` rows — new
categories automatically appear in `/api/health` and the
`business_context_search` tool. Swap the BM25 internals for a vector DB
behind the same three methods when scale demands it.

---

## 4. GitHub Copilot CLI specialist

Covered in [SETUP.md §5](SETUP.md); configuration reference:

| Env var | Default | Purpose |
|---|---|---|
| `COPILOT_CLI_PATH` | `copilot` | binary name or absolute path |
| `COPILOT_MODEL` | (CLI default) | per-task `--model` override |
| `COPILOT_ALLOW_ALL_TOOLS` | `true` | required for non-interactive `-p` runs |
| `COPILOT_TIMEOUT_SECONDS` | `180` | per-task wall clock |
| `COPILOT_WORKING_DIR` | server cwd | repo the Copilot session operates in |

Security note: `--allow-all-tools` gives each session full tool access inside
its working directory — scope `COPILOT_WORKING_DIR` deliberately. For
streaming/session reuse, the Copilot SDK slots in behind `run_copilot()` in
`tools/copilot.py` without touching the agents.
