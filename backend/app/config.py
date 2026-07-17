"""Application settings.

Everything is overridable through environment variables (or a `.env` file in
`backend/`).  The defaults are chosen so the project runs locally with **zero
configuration** — when no API key is present the model registry falls back to a
deterministic mock model that still exercises real tool-calling loops.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- server ---------------------------------------------------------
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "*"  # comma separated list, "*" for local dev

    # --- multi-frontier model strategy ----------------------------------
    # Every provider is reached through the OpenAI-compatible interface so a
    # single gateway (OpenAI, AI HWY, LiteLLM, OpenRouter, vLLM, ...) can front
    # any frontier model.  Point `openai_base_url` at the gateway and pick the
    # model id per role below.
    openai_api_key: str = ""
    openai_base_url: str = ""  # e.g. https://api.aihwy.example/v1 — empty = api.openai.com

    # Role → model mapping.  Different roles can be served by different
    # frontier models behind the same interface (the "multi-frontier" bit).
    model_supervisor: str = "gpt-4o"       # routing / orchestration decisions
    model_worker: str = "gpt-4o-mini"      # tool-running specialist agents
    model_critic: str = "gpt-4o"           # reflection / critique passes
    model_fast: str = "gpt-4o-mini"        # summaries, titles, cheap calls

    temperature: float = 0.2

    # --- agent loop ------------------------------------------------------
    max_agent_iterations: int = 8   # recursion guard for tool loops
    max_reflection_rounds: int = 2  # draft -> critique -> refine rounds

    # --- custom Snowflake MCP server (optional, off by default) ----------
    # The server holds NO credentials: identity is supplied at runtime — Okta
    # browser SSO locally (stdio), or the caller's Okta OAuth token when hosted
    # (streamable_http). See app/mcp/README.md.
    snowflake_mcp_enabled: bool = False
    snowflake_mcp_transport: str = "stdio"  # "stdio" (local) | "streamable_http" (hosted)
    snowflake_mcp_url: str = ""             # hosted server URL, e.g. https://.../mcp
    mcp_server_command: str = ""            # python used to spawn the stdio server (default: current)

    # Snowflake connection config (NOT secrets — no password/token here).
    snowflake_account: str = ""
    snowflake_user: str = ""       # local browser-SSO identity (stdio only)
    snowflake_warehouse: str = ""
    snowflake_role: str = ""
    snowflake_database: str = ""
    snowflake_schema: str = ""
    snowflake_read_only: bool = True  # block write statements on the server

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def has_llm_credentials(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def snowflake_mcp_hosted(self) -> bool:
        return self.snowflake_mcp_enabled and self.snowflake_mcp_transport == "streamable_http"


@lru_cache
def get_settings() -> Settings:
    return Settings()
