"""In-memory conversation store keyed by session_id."""

from __future__ import annotations

from collections import defaultdict
from threading import Lock

from app.domain.entities import ChatMessage


class InMemoryConversationAdapter:
    def __init__(self) -> None:
        self._store: dict[int, list[ChatMessage]] = defaultdict(list)
        self._lock = Lock()

    def get_messages(self, session_id: int) -> list[ChatMessage]:
        with self._lock:
            return list(self._store.get(session_id, []))

    def append(self, session_id: int, message: ChatMessage) -> None:
        with self._lock:
            self._store[session_id].append(message)

    def clear(self, session_id: int) -> None:
        with self._lock:
            self._store.pop(session_id, None)
