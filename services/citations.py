"""Citation parsing and source-card formatting.

The model is told to cite context passages as [n]. After streaming finishes we
parse the answer, keep only numbers that map to a retrieved chunk, and build
source cards for exactly those, in the order they were first cited.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from typing import TypedDict

from services.retrieval import RetrievedChunk

# Matches [1], [1, 2], [1,2,3] and [1-3].
_CITATION_RE = re.compile(r"\[(\d+(?:\s*[,\u2013-]\s*\d+)*)\]")


class SourceCard(TypedDict):
    number: int
    doc_name: str
    location: str
    url: str | None
    snippet: str
    score: float


def extract_citations(answer: str, max_number: int | None = None) -> list[int]:
    """Cited passage numbers in first-seen order, without duplicates."""
    cited: list[int] = []
    for group in _CITATION_RE.findall(answer):
        numbers: list[int] = []
        for part in re.split(r"\s*,\s*", group):
            if re.search(r"[\u2013-]", part):
                lo, hi = (int(x) for x in re.split(r"\s*[\u2013-]\s*", part))
                numbers.extend(range(lo, hi + 1) if 0 < hi - lo < 20 else [lo, hi])
            else:
                numbers.append(int(part))
        for n in numbers:
            if n < 1 or (max_number is not None and n > max_number) or n in cited:
                continue
            cited.append(n)
    return cited


def make_snippet(text: str, limit: int = 240) -> str:
    """Collapse whitespace and cut on a word boundary."""
    flat = re.sub(r"\s+", " ", text).strip()
    if len(flat) <= limit:
        return flat
    cut = flat[:limit].rsplit(" ", 1)[0].rstrip(",;:.")
    return f"{cut}\u2026"


def build_source_cards(
    chunks: Sequence[RetrievedChunk],
    answer: str,
    link_for: Callable[[RetrievedChunk], str | None] | None = None,
) -> list[SourceCard]:
    by_number = {c.number: c for c in chunks}
    cards: list[SourceCard] = []
    for n in extract_citations(answer, max_number=len(chunks)):
        chunk = by_number.get(n)
        if chunk is None:
            continue
        cards.append(
            SourceCard(
                number=n,
                doc_name=chunk.doc_name,
                location=chunk.location,
                url=chunk.url or (link_for(chunk) if link_for else None),
                snippet=make_snippet(chunk.text),
                score=chunk.score,
            )
        )
    return cards
