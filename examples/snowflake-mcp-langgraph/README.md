# Snowflake MCP × LangGraph — copy-over validation example

A tiny, self-contained app to prove out the full loop on your work laptop:
a **LangGraph agent** connects to your **existing internal Snowflake MCP server**,
and drives a model served by your **internal proxy**. A minimal chat UI lets you
watch it connect, query a table, and answer.

It validates, end to end:

1. **Connects + auths** to your MCP server (green dot + tool list in the header).
2. You **ask about a specific table** in plain English.
3. The agent **queries that table** through the MCP server's tools (shown under
   "Tool activity — what it queried").
4. The **model behind your internal proxy** turns the rows into insights in the
   chat window.

Nothing here depends on the rest of the repo — copy this one folder over.

## Setup (on your internal laptop)

```bash
cd snowflake-mcp-langgraph
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env        # then edit .env — see below
python app.py               # serves http://127.0.0.1:8100
```

Open http://127.0.0.1:8100. On first load the app connects to the MCP server; if
that server uses OAuth (the default), **your browser opens an Okta/SSO login** —
exactly like VS Code — and you sign in as yourself. Once the header dot is green
with a tool list, #1 is proven. Then ask something like:

> Summarize `ANALYTICS.PUBLIC.ORDERS` — how many orders and total revenue?

## What to put in `.env`

Just two integration points:

**Your MCP server** (the one already running in your network):

| If your server is… | Set |
|---|---|
| networked (http) | `MCP_TRANSPORT=streamable_http`, `MCP_URL=https://…/mcp` |
| networked (SSE) | `MCP_TRANSPORT=sse`, `MCP_URL=https://…/sse` |
| a local process | `MCP_TRANSPORT=stdio`, `MCP_COMMAND`, `MCP_ARGS_JSON` |

The agent **auto-discovers** whatever tools your server exposes — you don't name
them here.

**Auth to the MCP server** — set `MCP_AUTH_MODE`:

| Mode | When | Set |
|---|---|---|
| `oauth` *(default)* | browser/SSO login like VS Code | `MCP_CLIENT_ID` (from the Snowflake team), loopback redirect settings |
| `bearer` | you already hold a static token | `MCP_AUTH_TOKEN` |
| `none` | server needs no auth | — |

### OAuth (browser/SSO) — how it maps to your VS Code flow

You told me: the Snowflake team gives you a **client ID**, VS Code opens an
Okta/SSO URL, you log in, and you're authenticated as yourself. This app does the
same thing (authorization-code + PKCE): it discovers the server's OAuth endpoints
automatically, opens your browser to Okta, captures the redirect on a local
loopback port, and uses the resulting token for every MCP call — so the server
runs as **you**, honoring your Snowflake grants.

You only set `MCP_CLIENT_ID` (+ optional `MCP_OAUTH_SCOPE`). Tokens are kept in
memory only, so each `python app.py` re-runs the login, matching a fresh session.

> **Redirect URI caveat (most likely snag):** the browser must redirect back to
> `http://localhost:8123/callback` (configurable). Your VS Code client ID may
> only allow VS Code's own redirect URIs. If the Okta login rejects the redirect,
> ask the Snowflake team to **allow this loopback redirect URI for your client
> ID** (or issue a public/native client that permits `http://localhost` with any
> port, per OAuth native-app best practice). Adjust the port with
> `MCP_REDIRECT_PORT` to match whatever they register.

**Your model proxy** (OpenAI-compatible): `OPENAI_BASE_URL`, `OPENAI_API_KEY`,
`MODEL_NAME`.

## Files

| File | What it is |
|---|---|
| `config.py` | env-driven settings + builds the MCP connection dict |
| `auth.py` | interactive OAuth (browser/SSO) — opens Okta, captures the callback, supplies the token |
| `agent.py` | connects via `langchain-mcp-adapters`, builds a LangGraph ReAct agent over the discovered tools + your proxied model |
| `app.py` | FastAPI: `/api/health` (connect check), `/api/chat` (run agent), serves the UI |
| `static/index.html` | the chat UI (vanilla JS, no build step) |

## Troubleshooting

- **Red dot / "not connected":** the header/hint shows the exact error. Usually
  `MCP_URL` wrong, the server needs auth, or TLS to an internal host.
- **Browser opens but login is rejected / "redirect_uri mismatch":** see the
  redirect-URI caveat above — the loopback URI isn't allowed for your client ID.
- **Browser never opens:** the terminal prints the auth URL — open it manually.
  Confirm `MCP_AUTH_MODE=oauth` and `MCP_CLIENT_ID` is set.
- **Connects but no tools listed:** the server exposes none, or the transport is
  mismatched (try `sse` vs `streamable_http`).
- **Answers but never queries:** confirm the MCP server actually exposes a query
  tool, and that your model supports tool calling.
- **Model errors:** check `OPENAI_BASE_URL`/`MODEL_NAME` against your proxy.

## How it works

```
 browser ──▶ FastAPI (/api/chat) ──▶ LangGraph ReAct agent
                                       │  model  ──▶ your internal proxy (OpenAI API)
                                       └─ tools  ──▶ MultiServerMCPClient ──▶ your MCP server ──▶ Snowflake
```

The agent loops: the model reads your question, calls the MCP query tool(s),
reads the rows, and writes the summary — all in one request.
