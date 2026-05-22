"""
Local test: Ollama (via LangChain ReAct) + Databricks SQL MCP.

Uses LangChain to orchestrate tools in software — no native Ollama tool-calling
required (works with gemma3:4b and similar models).

Prerequisites:
  - pip install -r requirements.txt
  - Copy settings.env.example to settings.env
  - databricks auth login
  - ollama serve && ollama pull <model>

Usage:
  python test_ollama_sql_mcp.py --list-tools
  python test_ollama_sql_mcp.py "Show 5 rows from samples.nyctaxi.trips"
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import requests
from databricks_mcp import DatabricksMCPClient
from databricks.sdk import WorkspaceClient

try:
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_core.tools import Tool
    from langchain_ollama import ChatOllama
    from langgraph.prebuilt import create_react_agent
except ImportError as e:
    raise SystemExit(
        "LangChain packages required. Install with:\n"
        "  pip install -r requirements.txt\n"
        f"Missing: {e}"
    ) from e

_PROJECT_DIR = Path(__file__).resolve().parent
_ENV_FILES = (_PROJECT_DIR / "settings.env", _PROJECT_DIR / ".env")

SYSTEM_PROMPT = """You are a data assistant with access to Databricks SQL via MCP tools.
Use the provided tools to run SQL against the workspace when the user asks about data.
Prefer read-only SELECT queries unless the user explicitly asks to modify data.
When calling a tool, pass a JSON object string with the required parameters.
After receiving tool results, summarize findings clearly for the user."""


def _load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        key, sep, value = line.partition("=")
        if not sep:
            continue
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key, value)


def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default).strip()


for _path in _ENV_FILES:
    _load_env_file(_path)

DATABRICKS_CLI_PROFILE = _env("DATABRICKS_CLI_PROFILE")
OLLAMA_HOST = _env("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = _env("OLLAMA_MODEL", "gemma3:4b")
DEFAULT_USER_QUERY = _env(
    "DEFAULT_USER_QUERY",
    "List the catalogs I have access to, or run a simple query to verify SQL access.",
)

MAX_AGENT_RECURSION = int(_env("MAX_AGENT_RECURSION", "12") or "12")
MAX_POLL_ATTEMPTS = 60
POLL_INTERVAL_SECONDS = 2.0

_POLL_NAME_RE = re.compile(r"poll|status|result|wait|fetch", re.I)
_PENDING_RE = re.compile(r"\b(PENDING|RUNNING|IN_PROGRESS|QUEUED)\b", re.I)


@dataclass
class ToolInfo:
    name: str
    description: str
    parameters_schema: dict[str, Any]
    exec_fn: Callable[..., str]


def _workspace_client() -> WorkspaceClient:
    if DATABRICKS_CLI_PROFILE:
        return WorkspaceClient(profile=DATABRICKS_CLI_PROFILE)
    return WorkspaceClient()


def _ollama_base_url(host: str) -> str:
    base = host.rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]
    return base


def _tool_result_text(response: Any) -> str:
    parts = []
    for block in response.content:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    return "".join(parts) if parts else str(response)


def _make_exec_fn(
    server_url: str, tool_name: str, ws: WorkspaceClient
) -> Callable[..., str]:
    def exec_fn(**kwargs: Any) -> str:
        client = DatabricksMCPClient(server_url=server_url, workspace_client=ws)
        result = client.call_tool(tool_name, kwargs)
        return _tool_result_text(result)

    return exec_fn


def fetch_sql_mcp_tools(ws: WorkspaceClient) -> tuple[str, list[ToolInfo]]:
    host = ws.config.host
    server_url = f"{host}/api/2.0/mcp/sql"
    print(f"MCP server: {server_url}")

    client = DatabricksMCPClient(server_url=server_url, workspace_client=ws)
    infos: list[ToolInfo] = []
    for t in client.list_tools():
        schema = dict(t.inputSchema or {})
        if "properties" not in schema:
            schema["properties"] = {}
        infos.append(
            ToolInfo(
                name=t.name,
                description=t.description or "",
                parameters_schema=schema,
                exec_fn=_make_exec_fn(server_url, t.name, ws),
            )
        )
    return server_url, infos


def _maybe_parse_json(text: str) -> Any:
    text = text.strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _find_poll_tools(tool_infos: list[ToolInfo]) -> list[ToolInfo]:
    return [t for t in tool_infos if _POLL_NAME_RE.search(t.name)]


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


def _poll_until_done(tool_infos: list[ToolInfo], initial_result: str) -> str:
    poll_tools = _find_poll_tools(tool_infos)
    if not poll_tools or not _needs_polling(initial_result):
        return initial_result

    result = initial_result
    for attempt in range(MAX_POLL_ATTEMPTS):
        parsed = _maybe_parse_json(result)
        poll_args_candidates: list[dict[str, Any]] = (
            _poll_args_from_result(parsed) if isinstance(parsed, dict) else [{}]
        )

        last_error: Exception | None = None
        polled = False
        for poll_tool in poll_tools:
            for args in poll_args_candidates:
                try:
                    result = poll_tool.exec_fn(**args)
                    polled = True
                    print(
                        f"  [poll {attempt + 1}] {poll_tool.name} -> "
                        f"{result[:200]}{'...' if len(result) > 200 else ''}"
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

        time.sleep(POLL_INTERVAL_SECONDS)

    return f"{result}\n\n(polling timed out after {MAX_POLL_ATTEMPTS} attempts)"


def _parse_tool_input(tool_input: str) -> dict[str, Any]:
    """Parse ReAct tool input (JSON object or plain text)."""
    raw = (tool_input or "").strip()
    if not raw:
        return {}
    if raw.startswith("{"):
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
        return {"input": parsed}
    return {"query": raw}


def _mcp_tool_to_langchain(ti: ToolInfo, all_tools: list[ToolInfo]) -> Tool:
    schema_text = json.dumps(ti.parameters_schema, indent=2)

    def _run(tool_input: str) -> str:
        args = _parse_tool_input(tool_input)
        print(f"  Tool call: {ti.name}({args})")
        try:
            out = ti.exec_fn(**args)
            out = _poll_until_done(all_tools, out)
        except Exception as e:
            out = f"Error invoking {ti.name}: {e}"
        preview = out[:500] + ("..." if len(out) > 500 else "")
        print(f"  Tool result: {preview}")
        return out

    description = (
        f"{ti.description}\n\n"
        f"Input: a JSON object string matching this schema:\n{schema_text}"
    ).strip()

    return Tool(
        name=ti.name,
        func=_run,
        description=description,
    )


def run_agent(user_query: str, ws: WorkspaceClient) -> str:
    _, tool_infos = fetch_sql_mcp_tools(ws)
    if not tool_infos:
        raise RuntimeError("No tools returned from SQL MCP server.")

    lc_tools = [_mcp_tool_to_langchain(ti, tool_infos) for ti in tool_infos]
    base = _ollama_base_url(OLLAMA_HOST)

    llm = ChatOllama(
        model=OLLAMA_MODEL,
        base_url=base,
        temperature=0,
    )
    agent = create_react_agent(llm, lc_tools)

    print(f"\n--- LangChain ReAct agent ({OLLAMA_MODEL}) ---\n")
    result = agent.invoke(
        {
            "messages": [
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=user_query),
            ]
        },
        config={"recursion_limit": MAX_AGENT_RECURSION},
    )

    messages = result.get("messages") or []
    if not messages:
        return "(empty response)"

    last = messages[-1]
    content = getattr(last, "content", last)
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
            elif isinstance(block, str):
                parts.append(block)
            else:
                parts.append(str(block))
        return "\n".join(parts).strip() or "(empty response)"
    return str(content).strip() or "(empty response)"


def _check_ollama() -> None:
    base = _ollama_base_url(OLLAMA_HOST)
    models: list[str] = []
    try:
        tags = requests.get(f"{base}/api/tags", timeout=10)
        if tags.ok:
            models = [m.get("name", "") for m in tags.json().get("models", [])]
    except requests.RequestException:
        pass
    print(
        f"Ollama: {base} | LangChain ReAct | "
        f"models: {', '.join(models[:8]) or '(could not list — is ollama serve running?)'}"
    )
    if models and not any(
        OLLAMA_MODEL == m or OLLAMA_MODEL in m or m.startswith(OLLAMA_MODEL)
        for m in models
    ):
        print(
            f"Warning: model '{OLLAMA_MODEL}' not in `ollama list`. "
            f"Run: ollama pull {OLLAMA_MODEL}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Test Ollama (LangChain) + Databricks SQL MCP"
    )
    parser.add_argument("query", nargs="?", default=DEFAULT_USER_QUERY)
    parser.add_argument(
        "--list-tools",
        action="store_true",
        help="Only list SQL MCP tools and exit",
    )
    args = parser.parse_args()

    if not any(p.is_file() for p in _ENV_FILES):
        print(
            "Warning: settings.env not found. "
            "Copy settings.env.example to settings.env.\n"
        )

    ws = _workspace_client()

    if args.list_tools:
        _, tool_infos = fetch_sql_mcp_tools(ws)
        print(f"\nFound {len(tool_infos)} tool(s):\n")
        for t in tool_infos:
            print(f"  - {t.name}")
            if t.description:
                print(f"      {t.description}")
            print(f"      parameters: {json.dumps(t.parameters_schema)[:400]}...")
        return

    _check_ollama()
    print(f"\nUser: {args.query}\n")
    answer = run_agent(args.query, ws)
    print("\n=== Assistant ===\n")
    print(answer)


if __name__ == "__main__":
    main()
