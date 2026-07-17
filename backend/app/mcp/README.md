# Custom Snowflake MCP server — dynamic, per-user credentials

This integration lets you share a Snowflake MCP tool with your team **without
anyone hardcoding their Okta password**. The core idea: the server holds *no*
user credentials. Identity is supplied at runtime, and one codebase
(`snowflake_server.py`) serves two shapes.

| | Local (`stdio`) | Hosted on OpenShift (`streamable_http`) |
|---|---|---|
| Who runs it | each teammate, their own process | one shared server, everyone |
| Snowflake auth | `authenticator=externalbrowser` (Okta SSO) | `authenticator=oauth`, caller's token |
| Where the credential comes from | the user's browser SSO | per-request `Authorization: Bearer` |
| Stored secrets | none | none (token is passed through) |
| Snowflake identity | the local user | each caller (per-user RBAC + audit) |

The one anti-pattern to avoid: a single shared Snowflake service account for all
hosted users. That collapses everyone into one identity and just relocates the
hardcoded-credential problem into a Secret. Token pass-through keeps each user
as themselves — matching how your company already does Okta SSO into Snowflake.

## Local use (recommended for sharing)

Each teammate sets their own identity — nothing secret is shared:

```bash
# backend/.env
SNOWFLAKE_MCP_ENABLED=true
SNOWFLAKE_MCP_TRANSPORT=stdio
SNOWFLAKE_ACCOUNT=acme-prod
SNOWFLAKE_USER=you@acme.com     # your Okta login; a browser window handles SSO
SNOWFLAKE_WAREHOUSE=ANALYTICS_WH
```

On the first tool call, Snowflake opens Okta SSO in the browser. No password is
stored, typed into config, or shared. The backend spawns the server as a
subprocess and injects this config as env (`app/mcp/client.py::_server_config`).

## Hosted use (OpenShift)

One-time platform setup (a Snowflake admin does this once):

1. Register an **External OAuth** security integration in Snowflake pointing at
   your Okta authorization server (issuer + audience). This is what lets
   Snowflake accept Okta-issued tokens as `authenticator=oauth`.
2. Build and push the image (`Dockerfile`), then `oc apply -f
   deploy/openshift/snowflake-mcp.yaml`. The server validates inbound Okta JWTs
   (`OKTA_ISSUER`/`OKTA_AUDIENCE`) before forwarding them to Snowflake.

Point the backend at it:

```bash
SNOWFLAKE_MCP_ENABLED=true
SNOWFLAKE_MCP_TRANSPORT=streamable_http
SNOWFLAKE_MCP_URL=https://snowflake-mcp.apps.your-openshift.example/mcp
```

Because Snowflake runs each query as the token's user, the backend must forward
**that user's** Okta token per request:

```python
from app.mcp.client import load_snowflake_tools

# `user_okta_token` comes from however your app authenticates the end user.
tools = await load_snowflake_tools(bearer_token=user_okta_token)
graph = build_react_graph(tools=[*DEFAULT_TOOLS, *tools]).compile(checkpointer=...)
```

> The startup loader (`startup_load_mcp_tools`) only auto-wires the **local**
> transport, where one identity serves the process. For the hosted per-user
> transport it deliberately does nothing — you load tools per request with the
> caller's token so identities never leak between users.

## Files

- `snowflake_server.py` — the FastMCP server (both transports, credential-free).
- `client.py` — loads the server's tools into the agents; injects env (stdio) or
  bearer token (http).
- `requirements.txt` — slim deps for the hosted container image.
- `Dockerfile` — builds the hosted server image.
- `../../deploy/openshift/snowflake-mcp.yaml` — Deployment/Service/Route/Config.

## Security notes

- The server never logs tokens; keep it that way.
- Prefer short-lived Okta access tokens with refresh handled by the backend.
- The server is read-only by default (`SNOWFLAKE_READ_ONLY=true`); it blocks
  write statements. Flip it only where you intend writes.
- Everything is off unless `SNOWFLAKE_MCP_ENABLED=true`, so the base app keeps
  running on the zero-config mock path.
