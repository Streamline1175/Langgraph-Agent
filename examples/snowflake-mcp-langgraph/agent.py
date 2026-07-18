"""LangGraph ReAct agent that talks to your existing Snowflake MCP server.

This is a pure MCP *client*: it connects to the server you already run, asks it
what tools it exposes (whatever your Snowflake tools are called), and lets the
model — served by your internal proxy — call them to answer questions.
"""

from __future__ import annotations

from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent

from config import get_settings

SYSTEM_PROMPT = (
    "You are a Snowflake data analyst assistant. You have tools, provided by an "
    "MCP server, that can query a Snowflake database. When the user asks about a "
    "table, use the tools to inspect and query it — describe the table if you are "
    "unsure of its columns, then run a focused query. Ground every factual claim "
    "in tool output. After querying, summarize the data as clear, concise insights "
    "(trends, notable values, counts). Never invent column names or numbers."
)


def build_model() -> ChatOpenAI:
    s = get_settings()
    kwargs: dict = {
        "model": s.model_name,
        "temperature": s.temperature,
        "api_key": s.openai_api_key or "not-needed",
    }
    if s.openai_base_url:
        kwargs["base_url"] = s.openai_base_url  # your internal proxy
    return ChatOpenAI(**kwargs)


async def load_mcp_tools() -> list:
    """Connect to the MCP server and return its tools (validates connect+auth)."""
    s = get_settings()
    connection = s.mcp_connection()
    # Interactive OAuth (browser/SSO) — attach the provider that drives the flow.
    if s.mcp_transport in ("streamable_http", "sse") and s.mcp_auth_mode == "oauth":
        if not s.mcp_client_id:
            raise RuntimeError("MCP_CLIENT_ID is required for oauth mode")
        from auth import build_oauth_provider

        connection["auth"] = build_oauth_provider(
            server_url=s.mcp_url,
            client_id=s.mcp_client_id,
            redirect_uri=s.redirect_uri,
            callback_host=s.mcp_redirect_host,
            callback_port=s.mcp_redirect_port,
            scope=s.mcp_oauth_scope or None,
        )
    client = MultiServerMCPClient({s.mcp_server_name: connection})
    return await client.get_tools()


async def build_agent():
    """Return (compiled_agent, tools). Raises if the MCP server is unreachable."""
    tools = await load_mcp_tools()
    model = build_model()
    try:  # `prompt` is the current arg name; older langgraph used `state_modifier`
        agent = create_react_agent(model, tools, prompt=SYSTEM_PROMPT)
    except TypeError:  # pragma: no cover
        agent = create_react_agent(model, tools, state_modifier=SYSTEM_PROMPT)
    return agent, tools
