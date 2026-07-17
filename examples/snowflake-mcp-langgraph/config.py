"""Configuration for the Snowflake-MCP + LangGraph validation example.

Everything is read from environment variables (or a `.env` file placed next to
this folder). Copy `.env.example` to `.env` and fill in your two integration
points: the internal MCP server, and the internal model proxy.
"""

from __future__ import annotations

import json
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- your existing internal MCP (Snowflake) server ------------------------
    # Transport of the server you already run inside the network.
    #   "streamable_http" | "sse"  -> networked server (set MCP_URL)
    #   "stdio"                    -> local subprocess (set MCP_COMMAND/MCP_ARGS)
    mcp_transport: str = "streamable_http"
    mcp_url: str = ""                 # e.g. https://snowflake-mcp.internal.acme/mcp
    mcp_server_name: str = "snowflake"
    # Auth to the MCP server, if it requires it:
    mcp_auth_token: str = ""          # sent as "Authorization: Bearer <token>"
    mcp_headers_json: str = ""        # extra headers as JSON, e.g. {"X-Env":"prod"}
    # stdio transport only:
    mcp_command: str = "python"
    mcp_args_json: str = "[]"         # JSON list, e.g. ["-m","your_server"]
    mcp_env_json: str = "{}"          # JSON dict of env for the subprocess

    # --- your internal model proxy (OpenAI-compatible) ------------------------
    openai_base_url: str = ""         # e.g. https://llm-proxy.internal.acme/v1
    openai_api_key: str = "not-needed"
    model_name: str = "gpt-4o"
    temperature: float = 0.0

    # --- server ---------------------------------------------------------------
    host: str = "127.0.0.1"
    port: int = 8100

    def mcp_connection(self) -> dict:
        """Build the MultiServerMCPClient connection dict for the MCP server."""
        if self.mcp_transport in ("streamable_http", "sse"):
            if not self.mcp_url:
                raise RuntimeError("MCP_URL is required for the streamable_http/sse transport")
            conn: dict = {"transport": self.mcp_transport, "url": self.mcp_url}
            headers: dict[str, str] = {}
            if self.mcp_auth_token:
                headers["Authorization"] = f"Bearer {self.mcp_auth_token}"
            if self.mcp_headers_json.strip():
                headers.update(json.loads(self.mcp_headers_json))
            if headers:
                conn["headers"] = headers
            return conn
        # stdio
        env = json.loads(self.mcp_env_json or "{}")
        return {
            "transport": "stdio",
            "command": self.mcp_command,
            "args": json.loads(self.mcp_args_json or "[]"),
            "env": env or None,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
