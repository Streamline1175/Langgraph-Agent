"""Tiny FastAPI app + chat UI to validate the Snowflake-MCP LangGraph integration.

Endpoints
---------
GET  /               -> the single-page chat UI
GET  /api/health     -> connects to the MCP server and lists its tools (validates
                        connect + auth); echoes the model/proxy config
POST /api/chat       -> runs the agent on one message and returns the answer plus
                        the tool activity (what it queried), so you can see it work

Run:  uvicorn app:app --host 127.0.0.1 --port 8100   (from this folder)
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from agent import build_agent
from config import get_settings

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("snowflake-mcp-example")

app = FastAPI(title="Snowflake MCP × LangGraph — validation")
_STATIC = Path(__file__).parent / "static"

# Cache the compiled agent after the first successful build.
_AGENT = None
_TOOLS: list = []


async def _ensure_agent():
    global _AGENT, _TOOLS
    if _AGENT is None:
        _AGENT, _TOOLS = await build_agent()
    return _AGENT


@app.get("/")
async def index():
    return FileResponse(_STATIC / "index.html")


@app.get("/api/health")
async def health():
    """Validate #1: we can reach + auth to the MCP server and see its tools."""
    s = get_settings()
    info = {
        "mcp_transport": s.mcp_transport,
        "mcp_target": s.mcp_url or f"{s.mcp_command} {s.mcp_args_json}",
        "model": s.model_name,
        "proxy": s.openai_base_url or "api.openai.com (default)",
    }
    try:
        await _ensure_agent()
        info["ok"] = True
        info["tools"] = [t.name for t in _TOOLS]
    except Exception as exc:  # noqa: BLE001 — surface the failure to the UI
        info["ok"] = False
        info["error"] = f"{type(exc).__name__}: {exc}"
    return info


class ChatIn(BaseModel):
    message: str


def _extract_steps(messages: list) -> list[dict]:
    """Pull tool calls + their results out of the message trace for display."""
    results: dict[str, str] = {}
    for m in messages:
        if getattr(m, "type", None) == "tool" or m.__class__.__name__ == "ToolMessage":
            results[getattr(m, "tool_call_id", "")] = str(getattr(m, "content", ""))
    steps: list[dict] = []
    for m in messages:
        for call in getattr(m, "tool_calls", None) or []:
            out = results.get(call.get("id", ""), "")
            steps.append(
                {
                    "tool": call.get("name", ""),
                    "args": call.get("args", {}),
                    "result": out[:4000],
                }
            )
    return steps


@app.post("/api/chat")
async def chat(body: ChatIn):
    """Validate #2–#4: ask about a table, it queries, and answers from the model."""
    try:
        agent = await _ensure_agent()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"Cannot reach MCP server: {exc}"}
    try:
        state = await agent.ainvoke({"messages": [{"role": "user", "content": body.message}]})
        messages = state["messages"]
        answer = ""
        for m in reversed(messages):
            if m.__class__.__name__ == "AIMessage" and getattr(m, "content", ""):
                answer = m.content if isinstance(m.content, str) else str(m.content)
                break
        return {"ok": True, "answer": answer, "steps": _extract_steps(messages)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


if __name__ == "__main__":
    import uvicorn

    s = get_settings()
    uvicorn.run("app:app", host=s.host, port=s.port, reload=False)
