"""Outbound port: chat agent (LLM + tools orchestration)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from app.domain.entities import AgentTurnResult, ChatMessage


class ChatAgentPort(Protocol):
    def ask(
        self,
        user_query: str,
        *,
        history: Sequence[ChatMessage] | None = None,
    ) -> AgentTurnResult: ...
