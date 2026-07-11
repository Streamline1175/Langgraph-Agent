"""Pattern 3 — Reflection loop for iterating on complex questions.

The agent drafts an answer (with tools), a critic model reviews it, and the
generator revises until the critic approves or the round budget is spent:

    ┌───────────┐      ┌─────────┐  REVISE  ┌───────────┐
    │ generate  │ ───► │ critique│ ───────► │  refine   │ ─┐
    │ (ReAct)   │      │ (critic)│          │ (worker)  │  │
    └───────────┘      └────┬────┘ ◄────────┴───────────┘◄─┘
                            │ APPROVED / budget spent
                            ▼
                           END

Generator and critic can be *different frontier models* (see the model
registry) — a cheap fast model drafting with an expensive model reviewing, or
vice versa, is the multi-frontier strategy in action.
"""

from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from ..config import get_settings
from ..models.registry import get_model
from .react_agent import DEFAULT_TOOLS, REACT_SYSTEM_PROMPT, build_react_graph
from .state import AgentState

CRITIC_PROMPT = (
    "You are a rigorous reviewer. Critique the assistant's latest answer to "
    "the user's question. If it is accurate, well-grounded and complete, "
    "reply exactly 'APPROVED' followed by one sentence of praise. Otherwise "
    "reply 'REVISE:' followed by specific, actionable feedback."
)

REFINE_PROMPT = (
    "Revise your previous answer using the reviewer's feedback. Keep what was "
    "good, fix what was flagged, and reply with the full improved answer only."
)


def build_reflection_graph() -> StateGraph:
    settings = get_settings()
    generator = build_react_graph(
        model=get_model("worker"),
        tools=DEFAULT_TOOLS,
        system_prompt=REACT_SYSTEM_PROMPT,
        node_name="generate",
    ).compile()
    critic_model = get_model("critic")
    refine_model = get_model("worker")

    def generate_node(state: AgentState, config) -> dict:
        result = generator.invoke({"messages": state["messages"]}, config)
        # Keep only the messages the subgraph added.
        new = result["messages"][len(state["messages"]):]
        return {"messages": new}

    def critique_node(state: AgentState) -> dict:
        messages = [SystemMessage(content=CRITIC_PROMPT), *state["messages"]]
        verdict = critic_model.invoke(messages)
        # Tag the critique so the UI can render it distinctly and the router
        # can find it.
        verdict.additional_kwargs = {**verdict.additional_kwargs, "role": "critic"}
        return {"messages": [verdict]}

    def refine_node(state: AgentState) -> dict:
        messages = [
            SystemMessage(content=REACT_SYSTEM_PROMPT),
            *state["messages"],
            HumanMessage(content=REFINE_PROMPT),
        ]
        return {"messages": [refine_model.invoke(messages)]}

    def after_critique(state: AgentState) -> str:
        last = state["messages"][-1]
        rounds = sum(
            1
            for m in state["messages"]
            if isinstance(m, AIMessage)
            and m.additional_kwargs.get("role") == "critic"
        )
        if str(last.content).strip().upper().startswith("APPROVED"):
            return END
        if rounds >= settings.max_reflection_rounds:
            return END
        return "refine"

    graph = StateGraph(AgentState)
    graph.add_node("generate", generate_node)
    graph.add_node("critique", critique_node)
    graph.add_node("refine", refine_node)
    graph.add_edge(START, "generate")
    graph.add_edge("generate", "critique")
    graph.add_conditional_edges(
        "critique", after_critique, {"refine": "refine", END: END}
    )
    graph.add_edge("refine", "critique")
    return graph
