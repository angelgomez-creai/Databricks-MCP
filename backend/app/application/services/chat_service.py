"""Orchestrate conversation memory, transcript, and the chat agent."""

from __future__ import annotations

from app.application.ports.chat_agent import ChatAgentPort
from app.application.ports.conversation_memory import ConversationMemoryPort
from app.application.ports.transcript import TranscriptPort
from app.domain.entities import AgentTurnResult, ChatMessage


class ChatService:
    def __init__(
        self,
        agent: ChatAgentPort,
        memory: ConversationMemoryPort,
        transcript: TranscriptPort,
    ) -> None:
        self._agent = agent
        self._memory = memory
        self._transcript = transcript

    def handle(self, session_id: int, query: str) -> AgentTurnResult:
        history = self._memory.get_messages(session_id)
        turn = self._agent.ask(query, history=history)
        self._memory.append(session_id, ChatMessage(role="user", content=query))
        self._memory.append(
            session_id, ChatMessage(role="assistant", content=turn.answer)
        )
        self._transcript.append(session_id, "user", query)
        if turn.thinking.strip():
            self._transcript.append(session_id, "thinking", turn.thinking)
        self._transcript.append(session_id, "assistant", turn.answer)
        return turn
