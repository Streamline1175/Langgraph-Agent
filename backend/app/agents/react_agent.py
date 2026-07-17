"""Pattern 1 — ReAct agent (the fundamental building block).

A single agent loops between *reasoning* (the model decides) and *acting*
(tools execute) until it produces a final answer:

    ┌──────────┐   tool_calls   ┌───────┐
    │  agent   │ ─────────────► │ tools │
    │ (model)  │ ◄───────────── │       │
    └──────────┘                └───────┘
         │ no tool calls
         ▼
        END

Every other pattern in this project (supervisor sub-agents, the reflection
generator) is built from this same block.
"""

from __future__ import annotations

from typing import Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from ..config import get_settings
from ..mcp.client import get_loaded_mcp_tools
from ..models.registry import get_model
from ..tools.basic import calculator, current_time
from ..tools.business import business_context_search, list_business_categories
from .state import AgentState

DEFAULT_TOOLS: list[BaseTool] = [
    calculator,
    current_time,
    business_context_search,
    list_business_categories,
]

REACT_SYSTEM_PROMPT = (
    "You are a capable business assistant with access to tools, including a "
    "multi-source business context search (Jira tickets, CRM accounts, code "
    "repositories). Ground every answer about the business in tool results. "
    "Think step by step; call tools as many times as needed, then give a "
    "clear, well-structured final answer."
)


def build_react_graph(
    model: BaseChatModel | None = None,
    tools: Sequence[BaseTool] | None = None,
    system_prompt: str = REACT_SYSTEM_PROMPT,
    node_name: str = "agent",
) -> StateGraph:
    """Build (but don't compile) a ReAct loop over the given model and tools."""
    settings = get_settings()
    model = model or get_model("worker")
    if tools is None:
        # Append any Snowflake MCP tools loaded at startup (empty if disabled).
        tools = [*DEFAULT_TOOLS, *get_loaded_mcp_tools()]
    else:
        tools = list(tools)
    bound = model.bind_tools(tools)

    def agent_node(state: AgentState) -> dict:
        messages = [SystemMessage(content=system_prompt), *state["messages"]]
        # Recursion guard: count AI tool-call rounds since the last human turn.
        rounds = sum(
            1
            for m in state["messages"]
            if isinstance(m, AIMessage) and m.tool_calls
        )
        if rounds >= settings.max_agent_iterations:
            return {
                "messages": [
                    AIMessage(
                        content="I reached my tool-call budget; here is my best "
                        "answer from what I gathered so far."
                    )
                ]
            }
        response = bound.invoke(messages)
        return {"messages": [response]}

    def should_continue(state: AgentState) -> str:
        last = state["messages"][-1]
        if isinstance(last, AIMessage) and last.tool_calls:
            return "tools"
        return END

    graph = StateGraph(AgentState)
    graph.add_node(node_name, agent_node)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, node_name)
    graph.add_conditional_edges(node_name, should_continue, {"tools": "tools", END: END})
    graph.add_edge("tools", node_name)
    return graph
