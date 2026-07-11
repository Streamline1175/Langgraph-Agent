"""Shared LangGraph state definitions."""

from __future__ import annotations

from typing import Annotated

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict


class AgentState(TypedDict):
    """Conversation state shared by every pattern.

    `messages` uses the `add_messages` reducer so each node appends rather
    than overwrites — this is what makes multi-turn, multi-agent flows
    composable.
    """

    messages: Annotated[list[BaseMessage], add_messages]
