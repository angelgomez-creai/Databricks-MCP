"""Outbound port: Databricks SQL MCP."""

from __future__ import annotations

from typing import Any, Protocol

from app.domain.entities import McpToolDef


class SqlMcpPort(Protocol):
    @property
    def server_url(self) -> str: ...

    @property
    def workspace_host(self) -> str: ...

    async def alist_tool_definitions(self) -> list[McpToolDef]: ...

    def list_tool_definitions(self) -> list[McpToolDef]: ...

    def call_tool(self, name: str, arguments: dict[str, Any]) -> str: ...

    def ping(self) -> bool: ...
