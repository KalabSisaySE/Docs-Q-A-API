"""An offline, extractive chat model.

Used when no GEMINI_API_KEY is configured (local demo, CI). It reads the numbered
context passages out of the prompt built by `services.prompts`, picks the sentences
that overlap most with the question and streams them back word by word, with
citations. It never invents text, so it also exercises the "not in the documents"
path honestly.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator, Iterator
from typing import Any

from langchain_core.callbacks import (
    AsyncCallbackManagerForLLMRun,
    CallbackManagerForLLMRun,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult

from services.hashing_embeddings import tokenize
from services.prompts import CONTEXT_CLOSE, CONTEXT_OPEN, NOT_FOUND_MESSAGE, QUESTION_PREFIX

_PASSAGE_RE = re.compile(r"^\[(\d+)\] Source: .*$", re.MULTILINE)
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n+")


def parse_prompt(prompt: str) -> tuple[str, dict[int, str]]:
    """Return (question, {passage number: passage text}) from a built prompt."""
    question = prompt.rsplit(QUESTION_PREFIX, 1)[-1].strip()
    start, end = prompt.find(CONTEXT_OPEN), prompt.find(CONTEXT_CLOSE)
    passages: dict[int, str] = {}
    if start == -1 or end == -1:
        return question, passages
    context = prompt[start + len(CONTEXT_OPEN) : end]
    headers = list(_PASSAGE_RE.finditer(context))
    for i, header in enumerate(headers):
        body_end = headers[i + 1].start() if i + 1 < len(headers) else len(context)
        passages[int(header.group(1))] = context[header.end() : body_end].strip()
    return question, passages


PRICE_WORDS = frozenset({"pric", "much", "pay", "charg", "expensiv", "cheap"})


def _units(text: str) -> list[tuple[str, str]]:
    """Split a passage into (heading, sentence) units. Markdown tables become
    "cell: cell, cell" lines; headings are kept as context, not as answers."""
    units: list[tuple[str, str]] = []
    heading = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or set(line) <= set("|-: "):
            continue
        if line.startswith("#"):
            heading = line.lstrip("#").strip()
            continue
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|") if c.strip()]
            line = f"{cells[0]}: {', '.join(cells[1:])}" if len(cells) > 1 else " ".join(cells)
        line = re.sub(r"^(?:[-*\u2022]|\d+[.)])\s+", "", line).replace("**", "")
        for sentence in _SENTENCE_RE.split(line):
            if len(sentence.strip()) >= 15:
                units.append((heading, sentence.strip()))
    return units


def extractive_answer(question: str, passages: dict[int, str], max_sentences: int = 3) -> str:
    q_terms = set(tokenize(question))
    if not q_terms or not passages:
        return NOT_FOUND_MESSAGE
    wants_price = bool(q_terms & PRICE_WORDS)

    scored: list[tuple[float, int, int, str]] = []
    for number, text in passages.items():
        for position, (heading, sentence) in enumerate(_units(text)):
            terms = set(tokenize(sentence))
            overlap = len(q_terms & terms) + 0.5 * len(q_terms & set(tokenize(heading)) - terms)
            if not overlap:
                continue
            score = overlap / len(q_terms)
            if wants_price and "$" in sentence:
                score += 0.4
            scored.append((score, number, position, sentence))

    if not scored or max(s[0] for s in scored) < 0.34:
        return NOT_FOUND_MESSAGE

    scored.sort(key=lambda s: (-s[0], s[1], s[2]))
    picked = sorted(scored[:max_sentences], key=lambda s: (s[1], s[2]))
    lines = []
    for _, number, _, sentence in picked:
        sentence = sentence if sentence.endswith((".", "!", "?")) else f"{sentence}."
        lines.append(f"- {sentence[:-1]} [{number}]{sentence[-1]}")
    return "Here's what the documents say:\n\n" + "\n".join(lines)


class OfflineExtractiveChatModel(BaseChatModel):
    """Deterministic stand-in for an LLM that only quotes its context."""

    stream_delay: float = 0.015

    @property
    def _llm_type(self) -> str:
        return "offline-extractive"

    def _answer(self, messages: list[BaseMessage]) -> str:
        prompt = next(
            (m.text for m in reversed(messages) if isinstance(m, HumanMessage)),
            "",
        )
        return extractive_answer(*parse_prompt(prompt))

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        text = self._answer(messages)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        for token in re.findall(r"\S+\s*|\s+", self._answer(messages)):
            yield ChatGenerationChunk(message=AIMessageChunk(content=token))

    async def _astream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        for chunk in self._stream(messages, stop=stop):
            if self.stream_delay:
                await asyncio.sleep(self.stream_delay)
            yield chunk
