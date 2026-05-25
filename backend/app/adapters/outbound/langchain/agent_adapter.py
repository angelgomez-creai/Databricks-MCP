"""LangChain ReAct agent (implements ChatAgentPort)."""

from __future__ import annotations

import json
import logging

from collections.abc import Sequence

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from app.adapters.outbound.langchain.react_agent_factory import build_react_agent
from app.adapters.outbound.langchain.sql_tool_adapter import build_sql_tools
from app.application.ports.llm import LlmPort
from app.application.ports.sql_mcp import SqlMcpPort
from app.config.settings import Settings
from app.domain.entities import AgentTurnResult, ChatMessage

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a data assistant with access to Databricks SQL via MCP tools.
Use the provided tools to run SQL against the workspace when the user asks about data.
Prefer read-only SELECT queries unless the user explicitly asks to modify data.
When calling a tool, pass arguments matching each tool's parameter schema.
After receiving tool results, summarize findings clearly for the user."""

_THINKING_TRUNCATE = 4000


def _extract_text(content: object) -> str:
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
            elif isinstance(block, str):
                parts.append(block)
            else:
                parts.append(str(block))
        return "\n".join(parts).strip()
    return str(content).strip()


def _truncate(text: str, limit: int = _THINKING_TRUNCATE) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n...(truncated)"


def _format_thinking(messages: Sequence[BaseMessage]) -> str:
    parts: list[str] = []
    for msg in messages:
        if isinstance(msg, AIMessage):
            text = _extract_text(msg.content)
            tool_calls = getattr(msg, "tool_calls", None) or []
            if tool_calls:
                if text:
                    parts.append(f"**Reasoning**\n{text}")
                for tc in tool_calls:
                    name = tc.get("name", "tool") if isinstance(tc, dict) else getattr(tc, "name", "tool")
                    args = tc.get("args", {}) if isinstance(tc, dict) else getattr(tc, "args", {})
                    parts.append(
                        f"**Tool call: {name}**\n```json\n{json.dumps(args, indent=2, default=str)}\n```"
                    )
            elif text:
                parts.append(text)
        elif isinstance(msg, ToolMessage):
            name = getattr(msg, "name", None) or "tool"
            content = _truncate(_extract_text(msg.content))
            parts.append(f"**Tool result ({name})**\n{content}")
    return "\n\n".join(parts).strip()


def _split_turn(messages: Sequence[BaseMessage], input_len: int) -> AgentTurnResult:
    turn_messages = list(messages[input_len:])
    if not turn_messages:
        return AgentTurnResult(answer="(empty response)", thinking="")

    answer = "(empty response)"
    answer_idx: int | None = None
    for i in range(len(turn_messages) - 1, -1, -1):
        msg = turn_messages[i]
        if isinstance(msg, AIMessage) and not (getattr(msg, "tool_calls", None) or []):
            answer = _extract_text(msg.content) or "(empty response)"
            answer_idx = i
            break

    if answer_idx is None:
        last = turn_messages[-1]
        answer = _extract_text(getattr(last, "content", last)) or "(empty response)"
        thinking_messages = turn_messages[:-1]
    else:
        thinking_messages = turn_messages[:answer_idx]

    thinking = _format_thinking(thinking_messages)
    return AgentTurnResult(answer=answer, thinking=thinking)


class LangChainAgentAdapter:
    def __init__(
        self,
        settings: Settings,
        ollama: LlmPort,
        mcp: SqlMcpPort,
    ) -> None:
        self._settings = settings
        self._ollama = ollama
        tools = build_sql_tools(mcp)
        if not tools:
            raise RuntimeError("No tools returned from SQL MCP server.")
        # Model may request many tool_calls; tools node runs MCP one-by-one (not parallel).
        llm = ollama.get_llm().bind_tools(tools)
        self._agent = build_react_agent(llm, tools, SYSTEM_PROMPT)
        logger.info(
            "LangChain agent ready: model=%s, tools=%s (sequential MCP execution)",
            ollama.model,
            [t.name for t in tools],
        )

    def _build_messages(
        self,
        history: Sequence[ChatMessage] | None,
        user_query: str,
    ) -> list[SystemMessage | HumanMessage | AIMessage]:
        messages: list[SystemMessage | HumanMessage | AIMessage] = [
            SystemMessage(content=SYSTEM_PROMPT),
        ]
        for msg in history or ():
            if msg.role == "user":
                messages.append(HumanMessage(content=msg.content))
            else:
                messages.append(AIMessage(content=msg.content))
        messages.append(HumanMessage(content=user_query))
        return messages

    def ask(
        self,
        user_query: str,
        *,
        history: Sequence[ChatMessage] | None = None,
    ) -> AgentTurnResult:
        input_messages = self._build_messages(history, user_query)
        prior = len(history) if history else 0
        logger.info("User query: %s (history_turns=%s)", user_query[:200], prior)
        result = self._agent.invoke(
            {"messages": input_messages},
            config={"recursion_limit": self._settings.max_agent_recursion},
        )
        all_messages = result.get("messages") or []
        if not all_messages:
            return AgentTurnResult(answer="(empty response)", thinking="")
        return _split_turn(all_messages, len(input_messages))
