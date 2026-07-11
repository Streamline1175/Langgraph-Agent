# Setup Guide — clone to running in ~5 minutes

Everything here works with **zero API keys**: without credentials the backend
uses a deterministic mock model that still makes real tool calls, so you can
verify the full stack before wiring any provider.

## Prerequisites

| Requirement | Version | Check |
|---|---|---|
| Python | 3.11+ | `python3 --version` |
| Node.js | 18+ | `node --version` |
| (optional) GitHub Copilot CLI | latest | `copilot --version` |

## 1. Clone and start the backend

```bash
git clone https://github.com/Streamline1175/Langgraph-Agent.git
cd Langgraph-Agent/backend

python3 -m venv .venv && source .venv/bin/activate   # recommended
pip install -r requirements.txt

uvicorn app.main:app --reload --port 8000
```

Verify: `curl localhost:8000/api/health` →

```json
{"status": "ok", "live_models": false, "model_backend": "mock",
 "patterns": ["react", "supervisor", "reflection"],
 "rag_categories": ["crm", "jira", "repositories"]}
```

`"model_backend": "mock"` is expected until you configure a key (step 4).

## 2. Start the frontend

In a second terminal:

```bash
cd Langgraph-Agent/frontend
npm install
npm run dev
```

Open **http://localhost:5173**. The Vite dev server proxies `/api` and `/ws`
to the backend on :8000, so no CORS or URL configuration is needed.

> **Single-process alternative:** `npm run build` in `frontend/`, then just
> run the backend — the built UI is served at http://localhost:8000/.

> **Both at once:** `./scripts/dev.sh` from the repo root.

## 3. Smoke-test it

In the UI, try:

- *“Which customer renewal is at risk, and what is 15% of their ARR?”* — watch
  the RAG tool card and calculator fire.
- Switch the pattern chip to **Supervisor (A2A)** and ask again — the
  supervisor delegates to research/analyst specialists.
- Ask a follow-up in the same thread — history persists per `thread_id`.

Or run the test suite (11 end-to-end tests, no key needed):

```bash
cd backend && python -m pytest tests/ -v
```

## 4. Connect real models

```bash
cd backend && cp .env.example .env
```

Edit `.env`:

```env
OPENAI_API_KEY=sk-...
# For a gateway (AI HWY, LiteLLM, GitHub Models, internal service):
# OPENAI_BASE_URL=https://your-gateway/v1

MODEL_SUPERVISOR=gpt-4o        # orchestration decisions
MODEL_WORKER=gpt-4o-mini       # tool-running agents
MODEL_CRITIC=gpt-4o            # reflection reviews
```

Restart uvicorn; `/api/health` now reports `"model_backend":
"openai-compatible"`. Any OpenAI-compatible endpoint works — see
[INTEGRATION.md](INTEGRATION.md) for gateway-specific notes (Vertex, Bedrock,
GitHub Models, internal services).

## 5. (Optional) Enable the Copilot CLI specialist

Works with enterprise Copilot licenses:

```bash
npm install -g @github/copilot
copilot          # then run /login and complete device auth
```

That's it — the backend auto-detects the binary at call time. Recommended
`.env` additions:

```env
COPILOT_WORKING_DIR=/path/to/repo/copilot/should/work/in
# COPILOT_MODEL=claude-sonnet-4.5
```

Test it: in the UI ask *“use copilot to explain what this repository does”*
(ReAct pattern) or *“implement a null check in the payments module”*
(Supervisor pattern → `transfer_to_copilot`).

## 6. (Optional) Internal UI kit from Artifactory

See [UI_KIT.md](UI_KIT.md) — pull your company's React UI package from JFrog
and swap the console's look via `UI_THEME` / `UI_KIT` env vars.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `address already in use` on :8000 | another uvicorn is running: `pkill -f "uvicorn app.main"` |
| UI shows `disconnected` | backend not running, or you opened `dist/` without the backend — the WS client auto-reconnects with backoff once the backend is up |
| `mock model` shown but you set a key | the `.env` must live in `backend/` (or export the vars in the shell that runs uvicorn); restart uvicorn |
| Copilot tool says "not installed" | `copilot` not on the PATH of the *backend process*; set `COPILOT_CLI_PATH=/abs/path/to/copilot` |
| npm install fails on internal package | check `frontend/.npmrc` registry URL and that `ARTIFACTORY_TOKEN` is exported |
| threads vanish on backend restart | expected with `MemorySaver`; swap in a durable checkpointer (see INTEGRATION.md §Persistence) |
