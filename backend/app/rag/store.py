"""Multi-source business context store.

A small, dependency-free retrieval layer. Documents are grouped by *business
category* (jira, crm, repositories, ...) and scored with a BM25-style lexical
ranker. The public surface (`add`, `search`, `categories`) is intentionally
tiny so the backing implementation can be swapped for a real vector database
(pgvector, Chroma, Pinecone) or live connectors (Jira/CRM APIs) without
touching the agents — the tools only speak to this interface.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field


_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


@dataclass
class Document:
    id: str
    category: str
    title: str
    content: str
    source: str  # e.g. "jira:PROJ-142", "crm:acme-corp", "repo:payments-service"
    metadata: dict = field(default_factory=dict)


@dataclass
class SearchHit:
    document: Document
    score: float

    def render(self) -> str:
        d = self.document
        return f"[{d.source}] {d.title}\n{d.content}"


class BusinessContextStore:
    """In-memory BM25 index partitioned by business category."""

    K1 = 1.5
    B = 0.75

    def __init__(self) -> None:
        self._docs: dict[str, Document] = {}
        self._by_category: dict[str, list[str]] = defaultdict(list)

    # -- ingestion --------------------------------------------------------
    def add(self, doc: Document) -> None:
        self._docs[doc.id] = doc
        self._by_category[doc.category].append(doc.id)

    def add_all(self, docs: list[Document]) -> None:
        for d in docs:
            self.add(d)

    # -- retrieval --------------------------------------------------------
    def categories(self) -> list[str]:
        return sorted(self._by_category)

    def search(self, query: str, category: str = "all", k: int = 4) -> list[SearchHit]:
        if category == "all":
            ids = list(self._docs)
        else:
            ids = self._by_category.get(category, [])
        if not ids:
            return []

        corpus = {i: _tokens(self._docs[i].title + " " + self._docs[i].content) for i in ids}
        avg_len = sum(len(t) for t in corpus.values()) / len(corpus)
        df: Counter[str] = Counter()
        for toks in corpus.values():
            df.update(set(toks))
        n = len(corpus)

        q_tokens = _tokens(query)
        hits: list[SearchHit] = []
        for doc_id, toks in corpus.items():
            tf = Counter(toks)
            score = 0.0
            for term in q_tokens:
                if term not in tf:
                    continue
                idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
                denom = tf[term] + self.K1 * (1 - self.B + self.B * len(toks) / avg_len)
                score += idf * tf[term] * (self.K1 + 1) / denom
            if score > 0:
                hits.append(SearchHit(self._docs[doc_id], round(score, 4)))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:k]


# Module-level singleton, seeded at app startup.
store = BusinessContextStore()
