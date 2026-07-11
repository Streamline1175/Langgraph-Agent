"""RAG tools exposing the multi-source business context to agents."""

from __future__ import annotations

from typing import Literal

from langchain_core.tools import tool

from ..rag.store import store

Category = Literal["jira", "crm", "repositories", "all"]


@tool
def business_context_search(query: str, category: Category = "all") -> str:
    """Search internal business context (RAG) and return the most relevant snippets.

    Categories:
      - "jira": tickets, bugs, epics, sprint status
      - "crm": customer accounts, renewals, pipeline, churn notes
      - "repositories": codebase READMEs, architecture and CI notes
      - "all": search every source at once

    Use this before answering any question about the business, customers,
    engineering work, or internal systems.
    """
    hits = store.search(query, category=category, k=4)
    if not hits:
        return f"No business context found for '{query}' in category '{category}'."
    return "\n\n---\n\n".join(
        f"(score {h.score}) {h.render()}" for h in hits
    )


@tool
def list_business_categories() -> str:
    """List the business-context categories available for search."""
    return ", ".join(store.categories()) or "no categories loaded"
