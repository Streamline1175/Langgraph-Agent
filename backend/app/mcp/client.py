"""Load the Snowflake MCP server's tools into the LangGraph agents.

Two ways to reach the server, chosen by ``SNOWFLAKE_MCP_TRANSPORT``:

* ``stdio``           — spawn the server as a subprocess and inject *this* user's
                        Snowflake identity via env (local, browser-SSO path).
* ``streamable_http`` — connect to the hosted server on OpenShift and forward the
                        user's Okta OAuth token as a bearer header (per-user).

Everything here is **optional**. If ``SNOWFLAKE_MCP_ENABLED`` is false (the
default) or ``langchain-mcp-adapters`` isn't installed, the loaders return an
empty tool list and the rest of the app runs exactly as before.
"""

from __future__ import annotations

import logging
import sys
from typing import TYPE_CHECKING, Sequence

from ..config import get_settings

if TYPE_CHECKING:  # avoid importing langchain at module import time
    from langchain_core.tools import BaseTool

log = logging.getLogger(__name__)

# Populated once at startup (see ``startup_load_mcp_tools``) and read by the
# graph builders. Empty unless the integration is enabled *and* reachable.
_LOADED_TOOLS: list["BaseTool"] = []


def _server_config(bearer_token: str | None = None) -> dict:
    """Build a MultiServerMCPClient config entry from settings.

    ``bearer_token`` is only used for the hosted transport — it's the caller's
    Okta OAuth token, forwarded per request so Snowflake runs as that user.
    """
    s = get_settings()
    if s.snowflake_mcp_transport == "streamable_http":
        if not s.snowflake_mcp_url:
            raise RuntimeError("SNOWFLAKE_MCP_URL must be set for the hosted transport")
        headers: dict[str, str] = {}
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"
        return {"transport": "streamable_http", "url": s.snowflake_mcp_url, "headers": headers}

    # stdio: spawn the local server, injecting this user's identity via env.
    env = {
        "MCP_TRANSPORT": "stdio",
        "SNOWFLAKE_ACCOUNT": s.snowflake_account,
        "SNOWFLAKE_USER": s.snowflake_user,
        "SNOWFLAKE_WAREHOUSE": s.snowflake_warehouse,
        "SNOWFLAKE_ROLE": s.snowflake_role,
        "SNOWFLAKE_DATABASE": s.snowflake_database,
        "SNOWFLAKE_SCHEMA": s.snowflake_schema,
        "SNOWFLAKE_READ_ONLY": "true" if s.snowflake_read_only else "false",
    }
    return {
        "transport": "stdio",
        "command": s.mcp_server_command or sys.executable,
        "args": ["-m", "app.mcp.snowflake_server"],
        "env": {k: v for k, v in env.items() if v},
    }


async def load_snowflake_tools(bearer_token: str | None = None) -> list["BaseTool"]:
    """Connect to the configured Snowflake MCP server and return its tools.

    Call this **per user** with their token for the hosted transport; call it
    once at startup for the local (stdio) transport. Returns ``[]`` and logs a
    warning on any failure so the agent still starts.
    """
    s = get_settings()
    if not s.snowflake_mcp_enabled:
        return []
    try:
        from langchain_mcp_adapters.client import MultiServerMCPClient
    except ImportError:
        log.warning("langchain-mcp-adapters not installed; Snowflake MCP tools disabled.")
        return []
    try:
        client = MultiServerMCPClient({"snowflake": _server_config(bearer_token)})
        tools = await client.get_tools()
        log.info("Loaded %d Snowflake MCP tool(s) via %s.", len(tools), s.snowflake_mcp_transport)
        return list(tools)
    except Exception as exc:  # noqa: BLE001 — never let MCP wiring crash the app
        log.warning("Could not load Snowflake MCP tools (%s); continuing without them.", exc)
        return []


async def startup_load_mcp_tools() -> None:
    """Populate the module-level tool cache at application startup.

    Only meaningful for the local (stdio) transport, where a single Snowflake
    identity serves the whole process. For the hosted per-user transport, load
    tools per request with :func:`load_snowflake_tools(user_token)` instead.
    """
    global _LOADED_TOOLS
    s = get_settings()
    if not s.snowflake_mcp_enabled:
        return
    if s.snowflake_mcp_transport == "streamable_http":
        log.info(
            "Snowflake MCP is hosted/per-user: load tools per request with the "
            "caller's Okta token via load_snowflake_tools(token)."
        )
        return
    _LOADED_TOOLS = await load_snowflake_tools()


def get_loaded_mcp_tools() -> Sequence["BaseTool"]:
    """Return the tools loaded at startup (empty if the integration is off)."""
    return _LOADED_TOOLS
