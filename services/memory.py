"""Short conversation memory, keyed by knowledge base and browser session.

Only the last few turns are kept (CHAT_HISTORY_TURNS) so prompts stay small, and
entries expire after an hour of inactivity.
"""

from __future__ import annotations

import re

from django.conf import settings
from django.core.cache import cache

_SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
TTL_SECONDS = 60 * 60


def is_valid_session_id(session_id: str) -> bool:
    return bool(_SESSION_RE.match(session_id or ""))


def _key(kb_id: int, session_id: str) -> str:
    return f"chat-history:{kb_id}:{session_id}"


def load_history(kb_id: int, session_id: str) -> list[dict[str, str]]:
    return list(cache.get(_key(kb_id, session_id), []))


def append_turn(kb_id: int, session_id: str, question: str, answer: str) -> list[dict[str, str]]:
    history = load_history(kb_id, session_id)
    history += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]
    history = history[-settings.CHAT_HISTORY_TURNS * 2 :]
    cache.set(_key(kb_id, session_id), history, timeout=TTL_SECONDS)
    return history


def clear_history(kb_id: int, session_id: str) -> None:
    cache.delete(_key(kb_id, session_id))
