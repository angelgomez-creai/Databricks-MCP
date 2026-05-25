"""Outbound port: UI transcript persistence (includes thinking)."""

from __future__ import annotations

from typing import Protocol

from app.domain.entities import TranscriptMessage, TranscriptRole


class TranscriptPort(Protocol):
    def append(self, session_id: int, role: TranscriptRole, content: str) -> None: ...

    def get_messages(self, session_id: int) -> list[TranscriptMessage]: ...
