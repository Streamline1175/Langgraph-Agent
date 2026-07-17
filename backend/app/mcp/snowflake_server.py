"""Credential-free Snowflake MCP server (FastMCP).

The whole point of this file: **the server holds no user credentials.** Identity
is supplied at runtime, and the *same* code serves two deployment shapes:

    ┌────────────────────────────┬───────────────────────────────────────────┐
    │ LOCAL  (MCP_TRANSPORT=stdio)│ HOSTED (MCP_TRANSPORT=http, on OpenShift)  │
    ├────────────────────────────┼───────────────────────────────────────────┤
    │ each user runs their own    │ one shared server, many users              │
    │ process                     │                                            │
    │ Snowflake auth =            │ Snowflake auth =                           │
    │   externalbrowser (Okta SSO)│   oauth, token = caller's Okta bearer token│
    │ nothing is stored           │ nothing is stored — token is passed through│
    │ runs as the local user      │ runs as each caller (per-user RBAC)        │
    └────────────────────────────┴───────────────────────────────────────────┘

Run locally (each teammate does this, no shared secret):

    MCP_TRANSPORT=stdio \
    SNOWFLAKE_ACCOUNT=acme-prod SNOWFLAKE_USER=you@acme.com \
    python -m app.mcp.snowflake_server

Run hosted (container on OpenShift), validating Okta tokens and passing them on:

    MCP_TRANSPORT=http MCP_PORT=8080 \
    SNOWFLAKE_ACCOUNT=acme-prod \
    OKTA_ISSUER=https://acme.okta.com/oauth2/default \
    OKTA_AUDIENCE=snowflake \
    python -m app.mcp.snowflake_server
"""

from __future__ import annotations

import logging
import os
from typing import Any

from fastmcp import FastMCP

log = logging.getLogger("snowflake-mcp")

# ---------------------------------------------------------------------------
# Auth provider (hosted only): validate the inbound Okta JWT before any tool
# runs, so we never forward an unverified token to Snowflake. Import is guarded
# because the exact class moved across FastMCP versions — the server still runs
# for the local stdio case even if the hosted verifier isn't importable.
# ---------------------------------------------------------------------------
def _build_auth() -> Any | None:
    if os.environ.get("MCP_TRANSPORT", "stdio") != "http":
        return None  # stdio / local: no bearer tokens involved
    issuer = os.environ.get("OKTA_ISSUER")
    if not issuer:
        log.warning(
            "MCP_TRANSPORT=http but OKTA_ISSUER is unset — the server will accept "
            "UNVERIFIED tokens. Set OKTA_ISSUER/OKTA_AUDIENCE before production use."
        )
        return None
    jwks_uri = os.environ.get("OKTA_JWKS_URI") or issuer.rstrip("/") + "/v1/keys"
    audience = os.environ.get("OKTA_AUDIENCE")
    try:  # FastMCP >= 2.6
        from fastmcp.server.auth.providers.jwt import JWTVerifier

        return JWTVerifier(jwks_uri=jwks_uri, issuer=issuer, audience=audience)
    except Exception:  # pragma: no cover - older FastMCP fallback
        try:
            from fastmcp.server.auth import BearerAuthProvider

            return BearerAuthProvider(jwks_uri=jwks_uri, issuer=issuer, audience=audience)
        except Exception as exc:
            log.warning("Could not construct a JWT verifier (%s); tokens unverified.", exc)
            return None


mcp = FastMCP("snowflake", auth=_build_auth())


# ---------------------------------------------------------------------------
# Connection — the credential-injection point. Nothing here is hardcoded.
# ---------------------------------------------------------------------------
def _caller_token() -> str | None:
    """The caller's OAuth token, when running as a hosted HTTP server."""
    # Preferred: the token FastMCP already validated for this request.
    try:
        from fastmcp.server.dependencies import get_access_token

        at = get_access_token()
        if at and getattr(at, "token", None):
            return at.token
    except Exception:
        pass
    # Fallback: read the raw Authorization header (or a custom cred header).
    try:
        from fastmcp.server.dependencies import get_http_headers

        headers = get_http_headers()
        auth = headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            return auth[7:]
        return headers.get("x-snowflake-token") or None
    except Exception:
        return None


def _connect():
    """Open a Snowflake connection for *this* request — never a shared identity."""
    import snowflake.connector

    account = os.environ["SNOWFLAKE_ACCOUNT"]
    common = {
        "account": account,
        "warehouse": os.environ.get("SNOWFLAKE_WAREHOUSE") or None,
        "role": os.environ.get("SNOWFLAKE_ROLE") or None,
        "database": os.environ.get("SNOWFLAKE_DATABASE") or None,
        "schema": os.environ.get("SNOWFLAKE_SCHEMA") or None,
        "session_parameters": {"QUERY_TAG": "langgraph-mcp"},
    }

    token = _caller_token()
    if token:
        # HOSTED: run as the caller via their Okta OAuth token (per-user RBAC).
        return snowflake.connector.connect(authenticator="oauth", token=token, **common)

    # LOCAL: Okta SSO in the browser. No password touches this process.
    user = os.environ.get("SNOWFLAKE_USER")
    if not user:
        raise RuntimeError(
            "No caller token and SNOWFLAKE_USER is unset. For local use set "
            "SNOWFLAKE_USER and authenticate via browser SSO; for hosted use pass "
            "an OAuth bearer token."
        )
    return snowflake.connector.connect(
        user=user, authenticator="externalbrowser", **common
    )


_READ_ONLY = os.environ.get("SNOWFLAKE_READ_ONLY", "true").lower() in {"1", "true", "yes"}
_WRITE_PREFIXES = ("insert", "update", "delete", "merge", "drop", "create", "alter", "truncate", "grant", "revoke")


def _rows(cursor) -> list[dict]:
    cols = [c[0] for c in cursor.description]
    return [dict(zip(cols, row)) for row in cursor.fetchall()]


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------
@mcp.tool
def run_query(sql: str, max_rows: int = 200) -> list[dict]:
    """Run a SQL query against Snowflake and return up to ``max_rows`` rows.

    Runs as the current user's Snowflake identity (browser SSO locally, or the
    caller's OAuth token when hosted), so results honour that user's grants.
    Read-only by default — set SNOWFLAKE_READ_ONLY=false on the server to allow writes.
    """
    if _READ_ONLY and sql.lstrip().lower().startswith(_WRITE_PREFIXES):
        return [{"error": "server is read-only; write statements are blocked"}]
    with _connect() as con, con.cursor() as cur:
        cur.execute(sql)
        rows = _rows(cur)
    return rows[:max_rows]


@mcp.tool
def list_databases() -> list[dict]:
    """List the Snowflake databases the current user can see."""
    with _connect() as con, con.cursor() as cur:
        cur.execute("SHOW DATABASES")
        return _rows(cur)


@mcp.tool
def describe_table(table: str) -> list[dict]:
    """Describe a table's columns, e.g. ``ANALYTICS.PUBLIC.ORDERS``."""
    with _connect() as con, con.cursor() as cur:
        cur.execute(f"DESCRIBE TABLE {table}")
        return _rows(cur)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    if transport == "http":
        mcp.run(
            transport="streamable-http",
            host=os.environ.get("MCP_HOST", "0.0.0.0"),
            port=int(os.environ.get("MCP_PORT", "8080")),
        )
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
