"""LangChain tool bridge for SqlMcpPort."""

from __future__ import annotations

import json
import logging
from typing import Any

from langchain_core.tools import BaseTool, Tool

from app.application.ports.sql_mcp import SqlMcpPort
from app.domain.entities import McpToolDef

logger = logging.getLogger(__name__)


def parse_tool_input(tool_input: str) -> dict[str, Any]:
    raw = (tool_input or "").strip()
    if not raw:
        return {}
    if raw.startswith("{"):
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
        return {"input": parsed}
    return {"query": raw}


def _tool_from_definition(mcp: SqlMcpPort, tool_def: McpToolDef) -> BaseTool:
    schema_text = json.dumps(tool_def.parameters_schema, indent=2)

    def _run(tool_input: str) -> str:
        args = parse_tool_input(tool_input)
        logger.info("LangChain tool %s(%s)", tool_def.name, args)
        return mcp.call_tool(tool_def.name, args)

    description = (
        f"{tool_def.description}\n\n"
        f"Input: a JSON object string matching this schema:\n{schema_text}"
    ).strip()

    return Tool(name=tool_def.name, func=_run, description=description)


def build_sql_tools(mcp: SqlMcpPort) -> list[BaseTool]:
    return [_tool_from_definition(mcp, d) for d in mcp.list_tool_definitions()]
