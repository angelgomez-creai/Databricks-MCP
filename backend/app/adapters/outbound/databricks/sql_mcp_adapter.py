"""Databricks SQL MCP adapter (implements SqlMcpPort).

Uses the SDK sync API (list_tools / call_tool). Those call asyncio.run internally,
so startup must run warmup in a worker thread (see api lifespan).
Tool calls during /ask run in FastAPI's thread pool (no nested loop conflict).
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from databricks_mcp import DatabricksMCPClient
from databricks.sdk import WorkspaceClient

from app.config.settings import Settings
from app.domain.entities import McpToolDef

logger = logging.getLogger(__name__)

_POLL_NAME_RE = re.compile(r"poll|status|result|wait|fetch", re.I)
_POLL_TOOL_PREFERENCE = ("poll", "status", "result", "wait", "fetch")
_PENDING_RE = re.compile(r"\b(PENDING|RUNNING|IN_PROGRESS|QUEUED)\b", re.I)
_POLL_ID_KEYS = (
    "statement_id",
    "statementId",
    "operation_id",
    "operationId",
    "query_id",
    "queryId",
    "id",
)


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


def _select_poll_tool_name(tool_defs: list[McpToolDef]) -> str | None:
    matches = [t.name for t in tool_defs if _POLL_NAME_RE.search(t.name)]
    if not matches:
        return None
    lower_names = {name: name.lower() for name in matches}
    for pref in _POLL_TOOL_PREFERENCE:
        for name, lower in lower_names.items():
            if pref in lower:
                return name
    return matches[0]


def _poll_args_from_result(parsed: dict[str, Any]) -> dict[str, Any]:
    for key in _POLL_ID_KEYS:
        if key in parsed:
            return {key: parsed[key]}
    return {}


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
        self._poll_tool_name: str | None = None
        self._mcp_client = DatabricksMCPClient(
            server_url=self._server_url,
            workspace_client=self._ws,
        )
        logger.info("SQL MCP server: %s", self._server_url)
        logger.info("MCP client initialized (persistent, sync)")

    @property
    def server_url(self) -> str:
        return self._server_url

    @property
    def workspace_host(self) -> str:
        return self._ws.config.host or ""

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

    def list_tool_definitions(self) -> list[McpToolDef]:
        if self._tool_defs is not None:
            return self._tool_defs
        mcp_tools = self._mcp_client.list_tools()
        self._tool_defs = self._tools_to_defs(mcp_tools)
        return self._tool_defs

    def warmup(self) -> list[McpToolDef]:
        """Load tool definitions once at startup."""
        return self.list_tool_definitions()

    def _raw_call_tool(self, name: str, arguments: dict[str, Any]) -> str:
        result = self._mcp_client.call_tool(name, arguments)
        return _tool_result_text(result)

    def _resolve_poll_tool_name(self) -> str | None:
        if self._poll_tool_name is not None:
            return self._poll_tool_name
        tool_defs = self.list_tool_definitions()
        self._poll_tool_name = _select_poll_tool_name(tool_defs)
        if self._poll_tool_name:
            logger.info("Poll tool selected: %s", self._poll_tool_name)
        return self._poll_tool_name

    def _poll_until_done(self, initial_result: str) -> str:
        poll_tool = self._resolve_poll_tool_name()
        if not poll_tool or not _needs_polling(initial_result):
            return initial_result

        result = initial_result
        for attempt in range(self._settings.max_poll_attempts):
            parsed = _maybe_parse_json(result)
            poll_args = (
                _poll_args_from_result(parsed) if isinstance(parsed, dict) else {}
            )

            try:
                result = self._raw_call_tool(poll_tool, poll_args)
                logger.info(
                    "Poll %s/%s %s(%s) -> %s",
                    attempt + 1,
                    self._settings.max_poll_attempts,
                    poll_tool,
                    poll_args,
                    result[:200],
                )
            except Exception as exc:
                return f"{initial_result}\n\n(polling stopped: {exc})"

            if not _needs_polling(result):
                return result

            time.sleep(self._settings.poll_interval_seconds)

        return (
            f"{result}\n\n(polling timed out after "
            f"{self._settings.max_poll_attempts} attempts)"
        )

    def call_tool(self, name: str, arguments: dict[str, Any]) -> str:
        logger.info("MCP tool call: %s(%s)", name, arguments)
        result = self._raw_call_tool(name, arguments)
        result = self._poll_until_done(result)
        logger.debug("MCP tool result: %s", result[:500])
        return result

    def close(self) -> None:
        close_fn = getattr(self._mcp_client, "close", None)
        if callable(close_fn):
            try:
                close_fn()
                logger.info("MCP client closed")
            except Exception as exc:
                logger.warning("MCP client close failed: %s", exc)

    def ping(self) -> bool:
        try:
            if self._tool_defs is not None:
                return True
            self.warmup()
            return True
        except Exception as exc:
            logger.warning("Databricks SQL MCP ping failed: %s", exc)
            return False
