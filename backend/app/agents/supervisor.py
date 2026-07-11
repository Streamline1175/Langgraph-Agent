"""Pattern 2 — Supervisor with agent-to-agent (A2A) delegation.

A supervisor model owns the conversation and delegates discrete tasks to
specialist agents through *handoff tools*. Each specialist is a full ReAct
agent with its own model, tools and fresh working context — the supervisor and
specialists exchange only task/result messages, which is the A2A contract:

                       ┌────────────────┐
        user ────────► │   supervisor   │ ────────► final answer
                       └──────┬─────────┘
              transfer_to_*   │   ▲ task results
                   ┌──────────┴───┴──────────┐
                   ▼                         ▼
            ┌────────────┐            ┌────────────┐
            │  research  │            │  analyst   │
            │ (RAG tools)│            │ (math etc) │
            └────────────┘            └────────────┘

Because each specialist runs as a subgraph inside a handoff tool, the same
mechanism extends naturally to remote agents: replace the subgraph invocation
with a call to another service (e.g. an A2A/ACP endpoint) and nothing else
changes. `transfer_to_copilot` is exactly that — the specialist behind it is
the GitHub Copilot CLI agent running out-of-process, not a local subgraph.
"""

from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from ..models.registry import get_model
from ..tools.basic import calculator, current_time
from ..tools.business import business_context_search, list_business_categories
from ..tools.copilot import run_copilot
from .react_agent import build_react_graph
from .state import AgentState

SUPERVISOR_PROMPT = (
    "You are a supervisor orchestrating specialist agents. Break the user's "
    "request into tasks and delegate with the transfer tools:\n"
    "- transfer_to_research: questions needing internal business context "
    "(Jira tickets, CRM accounts, repositories).\n"
    "- transfer_to_analyst: calculations, quantitative comparisons, dates.\n"
    "- transfer_to_copilot: hands-on code work — reading, explaining, "
    "writing or reviewing code in the checked-out repository. Phrase the "
    "task as a complete standalone instruction.\n"
    "Delegate as many times as needed (you may call several), then "
    "synthesize one final, well-structured answer yourself. Do not answer "
    "business questions from memory — always delegate first."
)

RESEARCH_PROMPT = (
    "You are the research specialist. Use business_context_search across the "
    "jira, crm and repositories categories to gather facts for the task you "
    "were handed. Return a concise, source-cited summary."
)

ANALYST_PROMPT = (
    "You are the analyst specialist. Use the calculator for all arithmetic "
    "and show your working. Return a concise result."
)


def _build_specialist(name: str, prompt: str, tools: list) -> object:
    """A specialist is just the fundamental ReAct block with its own tools."""
    graph = build_react_graph(
        model=get_model("worker"), tools=tools, system_prompt=prompt, node_name=name
    )
    return graph.compile()


def build_supervisor_graph() -> StateGraph:
    research_agent = _build_specialist(
        "research", RESEARCH_PROMPT, [business_context_search, list_business_categories]
    )
    analyst_agent = _build_specialist("analyst", ANALYST_PROMPT, [calculator, current_time])

    def _run_specialist(agent, task: str, config: RunnableConfig) -> str:
        # A2A message passing: the specialist gets a fresh context containing
        # only the delegated task, and returns only its final message.
        result = agent.invoke({"messages": [HumanMessage(content=task)]}, config)
        return str(result["messages"][-1].content)

    @tool
    def transfer_to_research(task: str, config: RunnableConfig) -> str:
        """Hand a research task to the research agent (business context / RAG)."""
        return _run_specialist(research_agent, task, config)

    @tool
    def transfer_to_analyst(task: str, config: RunnableConfig) -> str:
        """Hand a quantitative task to the analyst agent (math, dates)."""
        return _run_specialist(analyst_agent, task, config)

    @tool
    def transfer_to_copilot(task: str) -> str:
        """Hand a code task to the GitHub Copilot CLI agent (A2A, out-of-process).

        Copilot runs its own agentic session against the configured repository
        — use for reading, explaining, writing or reviewing code. The task
        must be fully self-contained; Copilot cannot see this conversation.
        """
        return run_copilot(task)

    handoff_tools = [transfer_to_research, transfer_to_analyst, transfer_to_copilot]
    supervisor_model = get_model("supervisor").bind_tools(handoff_tools)

    def supervisor_node(state: AgentState) -> dict:
        messages = [SystemMessage(content=SUPERVISOR_PROMPT), *state["messages"]]
        return {"messages": [supervisor_model.invoke(messages)]}

    def route(state: AgentState) -> str:
        last = state["messages"][-1]
        if isinstance(last, AIMessage) and last.tool_calls:
            return "delegate"
        return END

    graph = StateGraph(AgentState)
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("delegate", ToolNode(handoff_tools))
    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges(
        "supervisor", route, {"delegate": "delegate", END: END}
    )
    graph.add_edge("delegate", "supervisor")
    return graph
