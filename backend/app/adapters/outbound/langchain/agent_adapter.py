"""LangChain ReAct agent (implements ChatAgentPort)."""

from __future__ import annotations

import logging

from collections.abc import Sequence

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.prebuilt import create_react_agent

from app.adapters.outbound.langchain.sql_tool_adapter import build_sql_tools
from app.application.ports.llm import LlmPort
from app.application.ports.sql_mcp import SqlMcpPort
from app.config.settings import Settings
from app.domain.entities import ChatMessage

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a data assistant with access to Databricks SQL via MCP tools.
Use the provided tools to run SQL against the workspace when the user asks about data.
Prefer read-only SELECT queries unless the user explicitly asks to modify data.
When calling a tool, pass arguments matching each tool's parameter schema.
After receiving tool results, summarize findings clearly for the user."""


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
        llm = ollama.get_llm()
        self._agent = create_react_agent(llm, tools)
        logger.info(
            "LangChain agent ready: model=%s, tools=%s",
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
    ) -> str:
        prior = len(history) if history else 0
        logger.info("User query: %s (history_turns=%s)", user_query[:200], prior)
        result = self._agent.invoke(
            {"messages": self._build_messages(history, user_query)},
            config={"recursion_limit": self._settings.max_agent_recursion},
        )
        messages = result.get("messages") or []
        if not messages:
            return "(empty response)"
        last = messages[-1]
        content = getattr(last, "content", last)
        text = _extract_text(content)
        return text or "(empty response)"
