"""RAG answer orchestration, independent of transport.

`stream_answer` yields protocol events that the WebSocket consumer forwards as
JSON. Keeping it separate from the consumer makes the flow easy to test and to
reuse (e.g. from an HTTP/SSE endpoint).
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Any

from asgiref.sync import sync_to_async
from django.urls import reverse

from services.citations import SourceCard, build_source_cards
from services.llm import get_chat_model
from services.prompts import NOT_FOUND_MESSAGE, build_messages
from services.retrieval import RetrievedChunk, build_retrieval_query, retrieve

logger = logging.getLogger(__name__)


@dataclass
class AnswerResult:
    answer: str = ""
    sources: list[SourceCard] = field(default_factory=list)
    retrieved: int = 0


def source_link(public_key: str, chunk: RetrievedChunk) -> str | None:
    if chunk.url:
        return chunk.url
    if chunk.document_id is None:
        return None
    link = reverse("knowledge:document_source", args=[public_key, chunk.document_id])
    return f"{link}#page={chunk.page}" if chunk.page else link


def chunk_text(chunk: Any) -> str:
    """Text of a streamed message chunk (string or content-block list)."""
    text = getattr(chunk, "text", None)
    if isinstance(text, str):
        return text
    content = getattr(chunk, "content", "")
    if isinstance(content, str):
        return content
    return "".join(part.get("text", "") for part in content if isinstance(part, dict))


async def stream_answer(
    *,
    kb_id: int,
    public_key: str,
    question: str,
    history: Sequence[dict[str, str]],
    result: AnswerResult,
) -> AsyncIterator[dict[str, Any]]:
    """Yield `token` events, then a `sources` event. Fills `result` as it goes."""
    query = build_retrieval_query(question, history)
    chunks = await sync_to_async(retrieve, thread_sensitive=False)(kb_id, query)
    result.retrieved = len(chunks)

    if not chunks:
        # Nothing relevant indexed: answer honestly without spending an LLM call.
        result.answer = NOT_FOUND_MESSAGE
        yield {"type": "token", "text": NOT_FOUND_MESSAGE}
        yield {"type": "sources", "sources": []}
        return

    messages = build_messages(question, [c.as_passage() for c in chunks], history)
    model = get_chat_model()
    parts: list[str] = []
    async for piece in model.astream(messages):
        text = chunk_text(piece)
        if text:
            parts.append(text)
            yield {"type": "token", "text": text}

    result.answer = "".join(parts).strip() or NOT_FOUND_MESSAGE
    if not parts:
        yield {"type": "token", "text": result.answer}
    result.sources = build_source_cards(chunks, result.answer, link_for=lambda c: source_link(public_key, c))
    yield {"type": "sources", "sources": result.sources}
