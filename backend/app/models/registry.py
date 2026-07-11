"""Multi-frontier model strategy.

The registry hands out chat models by *role* rather than by provider.  Every
role is served through the **OpenAI-compatible interface** (`ChatOpenAI`), so
swapping frontier models — or pointing the whole system at a gateway such as
AI HWY, LiteLLM or OpenRouter — is a pure configuration change:

    OPENAI_BASE_URL=https://your-ai-hwy-gateway/v1
    MODEL_SUPERVISOR=anthropic/claude-sonnet-4-5
    MODEL_WORKER=openai/gpt-4o-mini

When no credentials are configured the registry returns a deterministic
:class:`MockFrontierModel` so the whole stack (graphs, tool loops, streaming,
UI) works offline — the fundamental blocks stay identical, only the model
behind the interface changes.
"""

from __future__ import annotations

import json
import re
from typing import Any, Literal, Optional, Sequence

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable

from ..config import get_settings

ModelRole = Literal["supervisor", "worker", "critic", "fast"]


# ---------------------------------------------------------------------------
# Mock model — deterministic, key-free local development
# ---------------------------------------------------------------------------

_MATH_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*([+\-*/xX])\s*(-?\d+(?:\.\d+)?)")

# Hands-on code work routes to the Copilot CLI specialist when present.
_CODE_TASK_KEYWORDS = [
    "copilot",
    "write code",
    "implement",
    "refactor",
    "review the diff",
    "pull request",
    "fix the bug in",
]

_CATEGORY_KEYWORDS = {
    "jira": ["jira", "ticket", "sprint", "backlog", "epic", "story", "bug"],
    "crm": ["crm", "customer", "account", "deal", "pipeline", "churn", "renewal", "client"],
    "repositories": ["repo", "repositories", "code", "service", "deploy", "api", "architecture"],
}


class MockFrontierModel(BaseChatModel):
    """A keyword-driven stand-in for a frontier model.

    It emits *real* tool calls (so LangGraph tool loops behave exactly as they
    do with a live model) and synthesizes answers from tool results on the
    following turn.
    """

    role_name: str = "worker"
    bound_tools: list[dict] = []

    @property
    def _llm_type(self) -> str:
        return "mock-frontier"

    # -- tool binding ----------------------------------------------------
    def bind_tools(
        self,
        tools: Sequence[Any],
        **kwargs: Any,
    ) -> Runnable[LanguageModelInput, BaseMessage]:
        from langchain_core.utils.function_calling import convert_to_openai_tool

        specs = [convert_to_openai_tool(t) for t in tools]
        return self.model_copy(update={"bound_tools": specs})

    def _tool_names(self) -> set[str]:
        return {t["function"]["name"] for t in self.bound_tools}

    # -- deterministic "reasoning" ---------------------------------------
    def _decide(self, messages: list[BaseMessage]) -> AIMessage:
        last_human = next(
            (m for m in reversed(messages) if isinstance(m, HumanMessage)), None
        )
        query = last_human.content if last_human else ""
        query = query if isinstance(query, str) else json.dumps(query)
        q = query.lower()
        system = next((m for m in messages if isinstance(m, SystemMessage)), None)
        sys_text = (system.content or "").lower() if system else ""

        # Collect tool results that arrived after the last AI turn.
        tool_results: list[ToolMessage] = []
        for m in reversed(messages):
            if isinstance(m, ToolMessage):
                tool_results.append(m)
            elif isinstance(m, AIMessage) and m.tool_calls:
                break

        # ------------------------------------------------------------------
        # Critic role: approve after giving one round of feedback.
        # ------------------------------------------------------------------
        if "critique" in sys_text or self.role_name == "critic":
            prior_critiques = sum(
                1
                for m in messages
                if isinstance(m, AIMessage) and str(m.content).startswith("REVISE")
            )
            if prior_critiques == 0:
                return AIMessage(
                    content=(
                        "REVISE: Good start. Strengthen the answer by (1) stating "
                        "assumptions explicitly, (2) citing the business-context "
                        "sources used, and (3) closing with a concrete next step."
                    )
                )
            return AIMessage(content="APPROVED: the revised answer addresses the critique.")

        # ------------------------------------------------------------------
        # Supervisor role: route via handoff tools.
        # ------------------------------------------------------------------
        handoffs = [n for n in self._tool_names() if n.startswith("transfer_to_")]
        if handoffs:
            already_routed = any(
                isinstance(m, AIMessage) and m.tool_calls for m in messages
            )
            if already_routed and tool_results:
                return AIMessage(
                    content="Here is the consolidated result:\n\n"
                    + "\n\n".join(str(t.content) for t in reversed(tool_results))
                )
            if any(k in q for k in _CODE_TASK_KEYWORDS):
                target = "transfer_to_copilot"
            elif any(k in q for kws in _CATEGORY_KEYWORDS.values() for k in kws):
                target = "transfer_to_research"
            elif _MATH_RE.search(q):
                target = "transfer_to_analyst"
            else:
                target = "transfer_to_research"
            target = target if target in handoffs else handoffs[0]
            return AIMessage(
                content=f"Routing to {target.removeprefix('transfer_to_')} agent.",
                tool_calls=[{"name": target, "args": {"task": query}, "id": "route_1"}],
            )

        # ------------------------------------------------------------------
        # Worker role: answer from tool results if we have them...
        # ------------------------------------------------------------------
        if tool_results:
            parts = [str(t.content) for t in reversed(tool_results)]
            return AIMessage(
                content=(
                    "Based on the tools I ran, here is what I found:\n\n"
                    + "\n\n".join(f"- {p}" for p in parts)
                    + "\n\n(mock model — set OPENAI_API_KEY for live frontier reasoning)"
                )
            )

        # ...otherwise emit tool calls chosen by keyword.
        names = self._tool_names()
        calls: list[dict] = []
        if "copilot_coding_agent" in names and any(k in q for k in _CODE_TASK_KEYWORDS):
            calls.append(
                {
                    "name": "copilot_coding_agent",
                    "args": {"task": query},
                    "id": f"call_{len(calls) + 1}",
                }
            )
        m = _MATH_RE.search(q)
        if m and "calculator" in names:
            op = m.group(2).lower().replace("x", "*")
            calls.append(
                {
                    "name": "calculator",
                    "args": {"expression": f"{m.group(1)} {op} {m.group(3)}"},
                    "id": f"call_{len(calls) + 1}",
                }
            )
        if "business_context_search" in names:
            for category, kws in _CATEGORY_KEYWORDS.items():
                if any(k in q for k in kws):
                    calls.append(
                        {
                            "name": "business_context_search",
                            "args": {"query": query, "category": category},
                            "id": f"call_{len(calls) + 1}",
                        }
                    )
        if not calls and ("time" in q or "date" in q or "today" in q) and "current_time" in names:
            calls.append({"name": "current_time", "args": {}, "id": "call_1"})
        if not calls and "business_context_search" in names:
            # Default: sweep all business context so complex questions get data.
            calls.append(
                {
                    "name": "business_context_search",
                    "args": {"query": query, "category": "all"},
                    "id": "call_1",
                }
            )
        if calls:
            return AIMessage(content="", tool_calls=calls)

        return AIMessage(
            content=(
                f"(mock {self.role_name} model) I received: “{query}”. "
                "Configure OPENAI_API_KEY / OPENAI_BASE_URL to enable live frontier models."
            )
        )

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: Optional[list[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        msg = self._decide(messages)
        return ChatResult(generations=[ChatGeneration(message=msg)])


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------


def get_model(role: ModelRole = "worker") -> BaseChatModel:
    """Return the chat model configured for a given role.

    All live models are constructed through the OpenAI interface so any
    OpenAI-compatible gateway (AI HWY, OpenAI, LiteLLM, vLLM, ...) works.
    """
    settings = get_settings()
    if not settings.has_llm_credentials:
        return MockFrontierModel(role_name=role)

    from langchain_openai import ChatOpenAI

    model_id = {
        "supervisor": settings.model_supervisor,
        "worker": settings.model_worker,
        "critic": settings.model_critic,
        "fast": settings.model_fast,
    }[role]
    kwargs: dict[str, Any] = {
        "model": model_id,
        "api_key": settings.openai_api_key,
        "temperature": settings.temperature,
        "streaming": True,
    }
    if settings.openai_base_url:
        kwargs["base_url"] = settings.openai_base_url
    return ChatOpenAI(**kwargs)
