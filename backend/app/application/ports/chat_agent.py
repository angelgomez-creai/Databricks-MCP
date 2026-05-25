"""Outbound port: chat agent (LLM + tools orchestration)."""

from __future__ import annotations

from typing import Protocol


class ChatAgentPort(Protocol):
    def ask(self, user_query: str) -> str: ...
