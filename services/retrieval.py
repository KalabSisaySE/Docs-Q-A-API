"""Turning a question into numbered, citable context passages."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from django.conf import settings

from services import vectorstore
from services.prompts import ContextPassage


@dataclass(frozen=True)
class RetrievedChunk:
    number: int
    text: str
    doc_name: str
    document_id: int | None
    page: int | None
    url: str | None
    chunk_id: str
    score: float

    @property
    def location(self) -> str:
        if self.url:
            return self.url
        if self.page:
            return f"Page {self.page}"
        return ""

    @property
    def label(self) -> str:
        return f"{self.doc_name} ({self.location})" if self.location else self.doc_name

    def as_passage(self) -> ContextPassage:
        return ContextPassage(number=self.number, label=self.label, text=self.text)


def build_retrieval_query(question: str, history: Sequence[dict[str, str]]) -> str:
    """Follow-ups like "and how much is it?" retrieve poorly on their own, so the
    previous user question is folded in. Cheaper than an extra LLM rewrite call."""
    previous = [t["content"] for t in history if t.get("role") == "user"]
    if previous:
        return f"{previous[-1]}\n{question}"
    return question


def retrieve(
    kb_id: int,
    query: str,
    k: int | None = None,
    min_relevance: float | None = None,
) -> list[RetrievedChunk]:
    k = k or settings.RAG_TOP_K
    threshold = settings.RAG_MIN_RELEVANCE if min_relevance is None else min_relevance
    hits = [h for h in vectorstore.search(kb_id, query, k=k) if h.score >= threshold]

    chunks: list[RetrievedChunk] = []
    seen: set[str] = set()
    for hit in hits:
        chunk_id = str(hit.metadata.get("chunk_id", ""))
        if chunk_id in seen:
            continue
        seen.add(chunk_id)
        page = hit.metadata.get("page")
        chunks.append(
            RetrievedChunk(
                number=len(chunks) + 1,
                text=hit.text,
                doc_name=str(hit.metadata.get("doc_name", "Document")),
                document_id=hit.metadata.get("document_id"),
                page=int(page) if page not in (None, "", 0) else None,
                url=hit.metadata.get("url") or None,
                chunk_id=chunk_id,
                score=round(hit.score, 4),
            )
        )
    return chunks
