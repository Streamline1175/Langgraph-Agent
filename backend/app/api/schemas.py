"""Wire-format schemas shared by the REST and WebSocket surfaces."""

from __future__ import annotations

from typing import Any, Literal

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    thread_id: str = Field(default="default", max_length=128)
    pattern: Literal["react", "supervisor", "reflection"] = "react"


class MessageOut(BaseModel):
    id: str | None = None
    type: Literal["human", "ai", "tool", "critic"]
    content: str
    name: str | None = None
    tool_calls: list[dict[str, Any]] = []


def serialize_message(msg: BaseMessage) -> MessageOut | None:
    """Convert a LangChain message into the UI wire format."""
    if isinstance(msg, HumanMessage):
        return MessageOut(id=msg.id, type="human", content=str(msg.content))
    if isinstance(msg, AIMessage):
        kind = "critic" if msg.additional_kwargs.get("role") == "critic" else "ai"
        return MessageOut(
            id=msg.id,
            type=kind,
            content=str(msg.content),
            tool_calls=[
                {"name": tc["name"], "args": tc["args"]} for tc in msg.tool_calls
            ],
        )
    if isinstance(msg, ToolMessage):
        return MessageOut(
            id=msg.id, type="tool", content=str(msg.content), name=msg.name
        )
    return None


def serialize_history(messages: list[BaseMessage]) -> list[MessageOut]:
    out = []
    for m in messages:
        s = serialize_message(m)
        if s is not None:
            out.append(s)
    return out
