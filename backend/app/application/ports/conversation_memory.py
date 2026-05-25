"""Outbound port: conversation memory keyed by session."""

from __future__ import annotations

from typing import Protocol

from app.domain.entities import ChatMessage


class ConversationMemoryPort(Protocol):
    def get_messages(self, session_id: int) -> list[ChatMessage]: ...

    def append(self, session_id: int, message: ChatMessage) -> None: ...

    def clear(self, session_id: int) -> None: ...
