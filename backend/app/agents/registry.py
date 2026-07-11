"""Compiled agent graphs, one per pattern, sharing a checkpointer.

The shared :class:`MemorySaver` checkpointer is what enables *continuous
turn-based* conversations: every request carries a `thread_id`, LangGraph
restores that thread's message history, runs the graph, and persists the new
state. Swap `MemorySaver` for `SqliteSaver`/`PostgresSaver` for durable
threads across restarts.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph.state import CompiledStateGraph

from .react_agent import build_react_graph
from .reflection import build_reflection_graph
from .supervisor import build_supervisor_graph

AgentPattern = Literal["react", "supervisor", "reflection"]

PATTERNS: dict[AgentPattern, dict] = {
    "react": {
        "label": "ReAct (single agent)",
        "description": "One agent reasons and calls tools in a loop — the fundamental block.",
    },
    "supervisor": {
        "label": "Supervisor (A2A)",
        "description": "A supervisor delegates tasks to research/analyst specialists via handoff tools.",
    },
    "reflection": {
        "label": "Reflection (iterate)",
        "description": "Draft → critique → refine loop for complex questions and scenarios.",
    },
}

# One checkpointer shared across patterns so a thread keeps its history even
# if the client switches pattern mid-conversation.
checkpointer = MemorySaver()


@lru_cache
def get_graph(pattern: AgentPattern) -> CompiledStateGraph:
    builders = {
        "react": build_react_graph,
        "supervisor": build_supervisor_graph,
        "reflection": build_reflection_graph,
    }
    if pattern not in builders:
        raise ValueError(f"Unknown agent pattern: {pattern!r}")
    return builders[pattern]().compile(checkpointer=checkpointer)
