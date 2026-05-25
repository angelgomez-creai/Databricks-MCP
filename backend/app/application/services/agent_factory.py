"""Wire outbound adapters into the chat agent use case."""

from __future__ import annotations

from app.adapters.outbound.databricks.sql_mcp_adapter import DatabricksSqlMcpAdapter
from app.adapters.outbound.langchain.agent_adapter import LangChainAgentAdapter
from app.adapters.outbound.ollama.ollama_adapter import OllamaAdapter
from app.application.ports.chat_agent import ChatAgentPort
from app.application.ports.llm import LlmPort
from app.application.ports.sql_mcp import SqlMcpPort
from app.config.settings import Settings, settings


def create_chat_agent(cfg: Settings | None = None) -> ChatAgentPort:
    config = cfg or settings
    ollama = OllamaAdapter(config)
    mcp = DatabricksSqlMcpAdapter(config)
    return LangChainAgentAdapter(config, ollama, mcp)


async def create_chat_agent_async(
    cfg: Settings | None = None,
    ollama: LlmPort | None = None,
    mcp: SqlMcpPort | None = None,
) -> ChatAgentPort:
    config = cfg or settings
    ollama_adapter = ollama or OllamaAdapter(config)
    mcp_adapter = mcp or DatabricksSqlMcpAdapter(config)
    await mcp_adapter.alist_tool_definitions()
    return LangChainAgentAdapter(config, ollama_adapter, mcp_adapter)
