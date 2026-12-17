"""WebSocket chat endpoint: /ws/chat/<public_key>/

Protocol (JSON):

client -> server
    {"type": "question", "message": "...", "session_id": "..."}
    {"type": "reset", "session_id": "..."}
    {"type": "ping"}

server -> client
    {"type": "ready", "kb": {"name": ..., "description": ...}}
    {"type": "start", "id": "<answer id>"}
    {"type": "token", "id": ..., "text": "..."}          (streamed)
    {"type": "sources", "id": ..., "sources": [...]}     (only the cited ones)
    {"type": "end", "id": ..., "answer": "..."}
    {"type": "error", "code": "...", "message": "...", "retry_after"?: n}
"""

from __future__ import annotations

import logging
import uuid
from typing import Any
from urllib.parse import urlsplit

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.conf import settings

from apps.chat.services import AnswerResult, stream_answer
from apps.knowledge.models import KnowledgeBase
from services import memory, ratelimit
from services.net import client_ip_from_scope, header_from_scope

logger = logging.getLogger(__name__)

CLOSE_NOT_FOUND = 4404
CLOSE_FORBIDDEN_ORIGIN = 4403


@database_sync_to_async
def get_kb(public_key: str) -> KnowledgeBase | None:
    return KnowledgeBase.objects.filter(public_key=public_key).first()


class ChatConsumer(AsyncJsonWebsocketConsumer):
    kb: KnowledgeBase
    busy: bool = False

    async def connect(self) -> None:
        public_key = self.scope["url_route"]["kwargs"]["public_key"]
        kb = await get_kb(public_key)
        if kb is None:
            await self.close(code=CLOSE_NOT_FOUND)
            return
        if not self._origin_allowed(kb):
            await self.close(code=CLOSE_FORBIDDEN_ORIGIN)
            return
        self.kb = kb
        self.client_ip = client_ip_from_scope(self.scope)
        await self.accept()
        await self.send_json({"type": "ready", "kb": {"name": kb.name, "description": kb.description}})

    def _origin_allowed(self, kb: KnowledgeBase) -> bool:
        origin = header_from_scope(self.scope, "origin")
        if not origin:
            return True  # non-browser clients
        own_host = header_from_scope(self.scope, "host")
        if urlsplit(origin).netloc.lower() == own_host.lower():
            return True  # the app's own chat page
        return kb.origin_allowed(origin)

    async def receive_json(self, content: Any, **kwargs: Any) -> None:
        if not isinstance(content, dict):
            await self._error("bad_request", "Messages must be JSON objects.")
            return
        kind = content.get("type")
        if kind == "ping":
            await self.send_json({"type": "pong"})
        elif kind == "reset":
            session_id = str(content.get("session_id", ""))
            if memory.is_valid_session_id(session_id):
                memory.clear_history(self.kb.pk, session_id)
            await self.send_json({"type": "reset"})
        elif kind == "question":
            await self._handle_question(content)
        else:
            await self._error("bad_request", f"Unknown message type: {kind!r}.")

    async def _handle_question(self, content: dict[str, Any]) -> None:
        question = str(content.get("message", "")).strip()
        session_id = str(content.get("session_id", ""))
        if not question:
            await self._error("bad_request", "Please type a question.")
            return
        if len(question) > settings.CHAT_MAX_QUESTION_CHARS:
            await self._error("too_long", f"Questions are limited to {settings.CHAT_MAX_QUESTION_CHARS} characters.")
            return
        if not memory.is_valid_session_id(session_id):
            session_id = ""  # still answer, just without memory
        if self.busy:
            await self._error("busy", "Please wait for the current answer to finish.")
            return

        limit = ratelimit.hit("chat", self.client_ip, ratelimit.RateLimit.parse(settings.CHAT_RATE_LIMIT))
        if not limit.allowed:
            await self._error(
                "rate_limited",
                f"You're sending questions too quickly. Try again in {limit.retry_after}s.",
                retry_after=limit.retry_after,
            )
            return

        self.busy = True
        answer_id = uuid.uuid4().hex[:12]
        history = memory.load_history(self.kb.pk, session_id) if session_id else []
        result = AnswerResult()
        await self.send_json({"type": "start", "id": answer_id})
        try:
            async for event in stream_answer(
                kb_id=self.kb.pk,
                public_key=self.kb.public_key,
                question=question,
                history=history,
                result=result,
            ):
                await self.send_json({**event, "id": answer_id})
        except Exception:
            logger.exception("Answer generation failed for KB %s", self.kb.pk)
            await self._error("model_error", "Sorry, something went wrong while answering. Please try again.")
            return
        finally:
            self.busy = False

        if session_id:
            memory.append_turn(self.kb.pk, session_id, question, result.answer)
        await self.send_json({"type": "end", "id": answer_id, "answer": result.answer})

    async def _error(self, code: str, message: str, **extra: Any) -> None:
        await self.send_json({"type": "error", "code": code, "message": message, **extra})
