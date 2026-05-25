"""Domain entities (framework-agnostic)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class McpToolDef:
    name: str
    description: str
    parameters_schema: dict[str, Any]


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class AgentTurnResult:
    answer: str
    thinking: str = ""


TranscriptRole = Literal["user", "assistant", "thinking"]


@dataclass(frozen=True)
class TranscriptMessage:
    id: int
    session_id: int
    role: TranscriptRole
    content: str
    created_at: str
