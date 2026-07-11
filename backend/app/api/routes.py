"""HTTP + WebSocket surface for the agent runtime.

The WebSocket endpoint is the primary interface for the React Native UI: the
client sends one `chat` frame per user turn and receives a stream of typed
events (node transitions, tokens, tool activity, completed messages) until a
`done` frame closes the turn. Threads are continuous — every frame carries a
`thread_id` and LangGraph's checkpointer restores the conversation, so the
client can keep iterating on a scenario turn after turn.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import ValidationError

from ..agents.registry import PATTERNS, AgentPattern, get_graph
from ..config import get_settings
from ..rag.store import store
from .schemas import ChatRequest, serialize_history, serialize_message

logger = logging.getLogger(__name__)
router = APIRouter()


def _thread_config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


# ---------------------------------------------------------------------------
# REST
# ---------------------------------------------------------------------------


@router.get("/api/health")
def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "live_models": settings.has_llm_credentials,
        "model_backend": "openai-compatible" if settings.has_llm_credentials else "mock",
        "patterns": list(PATTERNS),
        "rag_categories": store.categories(),
    }


@router.get("/api/patterns")
def patterns() -> dict:
    return {"patterns": [{"id": k, **v} for k, v in PATTERNS.items()]}


@router.get("/api/threads/{thread_id}/messages")
def thread_messages(thread_id: str, pattern: AgentPattern = "react") -> dict:
    graph = get_graph(pattern)
    state = graph.get_state(_thread_config(thread_id))
    messages = state.values.get("messages", []) if state.values else []
    return {"thread_id": thread_id, "messages": serialize_history(messages)}


@router.post("/api/chat")
async def chat(req: ChatRequest) -> dict:
    """Synchronous (non-streaming) turn — handy for curl and integrations."""
    graph = get_graph(req.pattern)
    try:
        result = await graph.ainvoke(
            {"messages": [HumanMessage(content=req.message)]},
            _thread_config(req.thread_id),
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("chat turn failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {
        "thread_id": req.thread_id,
        "pattern": req.pattern,
        "messages": serialize_history(result["messages"]),
        "answer": str(result["messages"][-1].content),
    }


# ---------------------------------------------------------------------------
# WebSocket — streaming turn-based protocol
# ---------------------------------------------------------------------------


async def _stream_turn(ws: WebSocket, req: ChatRequest) -> None:
    graph = get_graph(req.pattern)
    config = _thread_config(req.thread_id)
    await ws.send_json(
        {"type": "accepted", "thread_id": req.thread_id, "pattern": req.pattern}
    )

    streamed_runs: set[str] = set()
    async for event in graph.astream_events(
        {"messages": [HumanMessage(content=req.message)]}, config, version="v2"
    ):
        kind = event["event"]
        meta = event.get("metadata", {})
        node = meta.get("langgraph_node", "")

        if kind == "on_chat_model_stream":
            chunk = event["data"]["chunk"]
            content = chunk.content
            if isinstance(content, list):  # some providers chunk as blocks
                content = "".join(
                    b.get("text", "") for b in content if isinstance(b, dict)
                )
            if content:
                streamed_runs.add(event["run_id"])
                await ws.send_json(
                    {
                        "type": "token",
                        "run_id": event["run_id"],
                        "node": node,
                        "content": content,
                    }
                )
        elif kind == "on_chat_model_end":
            msg = event["data"]["output"]
            if isinstance(msg, AIMessage):
                out = serialize_message(msg)
                await ws.send_json(
                    {
                        "type": "ai_message",
                        "run_id": event["run_id"],
                        "node": node,
                        "streamed": event["run_id"] in streamed_runs,
                        "message": out.model_dump() if out else None,
                    }
                )
        elif kind == "on_tool_start":
            await ws.send_json(
                {
                    "type": "tool_start",
                    "run_id": event["run_id"],
                    "node": node,
                    "name": event["name"],
                    "args": event["data"].get("input", {}),
                }
            )
        elif kind == "on_tool_end":
            output = event["data"].get("output")
            content = getattr(output, "content", output)
            await ws.send_json(
                {
                    "type": "tool_end",
                    "run_id": event["run_id"],
                    "node": node,
                    "name": event["name"],
                    "output": str(content),
                }
            )

    # Send the authoritative post-turn history so the client can reconcile.
    state = graph.get_state(config)
    messages = state.values.get("messages", []) if state.values else []
    await ws.send_json(
        {
            "type": "done",
            "thread_id": req.thread_id,
            "messages": [m.model_dump() for m in serialize_history(messages)],
        }
    )


@router.websocket("/ws/chat")
async def ws_chat(ws: WebSocket) -> None:
    await ws.accept()
    try:
        while True:
            frame = await ws.receive_json()
            if frame.get("type") != "chat":
                await ws.send_json(
                    {"type": "error", "message": f"unknown frame type {frame.get('type')!r}"}
                )
                continue
            try:
                req = ChatRequest(**{k: v for k, v in frame.items() if k != "type"})
            except ValidationError as exc:
                await ws.send_json({"type": "error", "message": exc.errors()[0]["msg"]})
                continue
            try:
                await _stream_turn(ws, req)
            except WebSocketDisconnect:
                raise
            except Exception as exc:  # noqa: BLE001 — report turn errors to the client
                logger.exception("streaming turn failed")
                await ws.send_json({"type": "error", "message": str(exc)})
    except WebSocketDisconnect:
        return
