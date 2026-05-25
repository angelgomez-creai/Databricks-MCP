"""Databricks SQL MCP adapter (implements SqlMcpPort)."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from databricks_mcp import DatabricksMCPClient
from databricks.sdk import WorkspaceClient

from app.config.settings import Settings
from app.domain.entities import McpToolDef

logger = logging.getLogger(__name__)

_POLL_NAME_RE = re.compile(r"poll|status|result|wait|fetch", re.I)
_PENDING_RE = re.compile(r"\b(PENDING|RUNNING|IN_PROGRESS|QUEUED)\b", re.I)


def _tool_result_text(response: Any) -> str:
    parts = []
    for block in response.content:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    return "".join(parts) if parts else str(response)


def _maybe_parse_json(text: str) -> Any:
    text = text.strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _needs_polling(text: str) -> bool:
    if _PENDING_RE.search(text):
        return True
    parsed = _maybe_parse_json(text)
    if isinstance(parsed, dict):
        for field in ("status", "state"):
            value = str(parsed.get(field, "")).upper()
            if value in ("PENDING", "RUNNING", "IN_PROGRESS", "QUEUED"):
                return True
    return False


def _poll_args_from_result(parsed: dict[str, Any]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = [{}]
    for key in (
        "statement_id",
        "statementId",
        "operation_id",
        "operationId",
        "query_id",
        "queryId",
        "id",
    ):
        if key in parsed:
            candidates.append({key: parsed[key]})
            snake = re.sub(r"([A-Z])", r"_\1", key).lower().lstrip("_")
            candidates.append({snake: parsed[key]})
    return candidates


class DatabricksSqlMcpAdapter:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        if settings.databricks_cli_profile:
            self._ws = WorkspaceClient(profile=settings.databricks_cli_profile)
        else:
            self._ws = WorkspaceClient()
        host = self._ws.config.host
        self._server_url = f"{host}/api/2.0/mcp/sql"
        self._tool_defs: list[McpToolDef] | None = None
        logger.info("SQL MCP server: %s", self._server_url)

    @property
    def server_url(self) -> str:
        return self._server_url

    @property
    def workspace_host(self) -> str:
        return self._ws.config.host or ""

    def _client(self) -> DatabricksMCPClient:
        return DatabricksMCPClient(
            server_url=self._server_url, workspace_client=self._ws
        )

    @staticmethod
    def _tools_to_defs(mcp_tools: list[Any]) -> list[McpToolDef]:
        defs: list[McpToolDef] = []
        for t in mcp_tools:
            schema = dict(t.inputSchema or {})
            if "properties" not in schema:
                schema["properties"] = {}
            defs.append(
                McpToolDef(
                    name=t.name,
                    description=t.description or "",
                    parameters_schema=schema,
                )
            )
        return defs

    async def alist_tool_definitions(self) -> list[McpToolDef]:
        if self._tool_defs is not None:
            return self._tool_defs

        client = self._client()
        mcp_tools = await client.alist_tools()
        self._tool_defs = self._tools_to_defs(mcp_tools)
        return self._tool_defs

    def list_tool_definitions(self) -> list[McpToolDef]:
        if self._tool_defs is not None:
            return self._tool_defs
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.alist_tool_definitions())
        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, self.alist_tool_definitions()).result()

    async def _araw_call_tool(self, name: str, arguments: dict[str, Any]) -> str:
        client = self._client()
        result = await client.acall_tool(name, arguments)
        return _tool_result_text(result)

    async def _apoll_until_done(self, initial_result: str) -> str:
        tool_defs = await self.alist_tool_definitions()
        poll_names = [t.name for t in tool_defs if _POLL_NAME_RE.search(t.name)]
        if not poll_names or not _needs_polling(initial_result):
            return initial_result

        result = initial_result
        for attempt in range(self._settings.max_poll_attempts):
            parsed = _maybe_parse_json(result)
            poll_args_candidates: list[dict[str, Any]] = (
                _poll_args_from_result(parsed) if isinstance(parsed, dict) else [{}]
            )

            last_error: Exception | None = None
            polled = False
            for poll_name in poll_names:
                for args in poll_args_candidates:
                    try:
                        result = await self._araw_call_tool(poll_name, args)
                        polled = True
                        logger.info(
                            "Poll %s/%s %s -> %s",
                            attempt + 1,
                            poll_name,
                            args,
                            result[:200],
                        )
                        break
                    except Exception as e:
                        last_error = e
                if polled:
                    break

            if not polled:
                if last_error:
                    return f"{initial_result}\n\n(polling stopped: {last_error})"
                return result

            if not _needs_polling(result):
                return result

            await asyncio.sleep(self._settings.poll_interval_seconds)

        return (
            f"{result}\n\n(polling timed out after "
            f"{self._settings.max_poll_attempts} attempts)"
        )

    async def acall_tool(self, name: str, arguments: dict[str, Any]) -> str:
        logger.info("MCP tool call: %s(%s)", name, arguments)
        result = await self._araw_call_tool(name, arguments)
        result = await self._apoll_until_done(result)
        logger.debug("MCP tool result: %s", result[:500])
        return result

    def _raw_call_tool(self, name: str, arguments: dict[str, Any]) -> str:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.acall_tool(name, arguments))
        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(
                asyncio.run, self.acall_tool(name, arguments)
            ).result()

    def call_tool(self, name: str, arguments: dict[str, Any]) -> str:
        return self._raw_call_tool(name, arguments)

    async def aping(self) -> bool:
        try:
            await self.alist_tool_definitions()
            return True
        except Exception as exc:
            logger.warning("Databricks SQL MCP ping failed: %s", exc)
            return False

    def ping(self) -> bool:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.aping())
        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, self.aping()).result()
