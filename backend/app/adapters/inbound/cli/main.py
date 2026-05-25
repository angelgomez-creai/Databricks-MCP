"""CLI inbound adapter."""

from __future__ import annotations

import argparse
import json
import logging

from app.adapters.outbound.databricks.sql_mcp_adapter import DatabricksSqlMcpAdapter
from app.adapters.outbound.ollama.ollama_adapter import OllamaAdapter
from app.application.services.agent_factory import create_chat_agent
from app.config.settings import settings

logging.basicConfig(level=logging.INFO)


def main() -> None:
    parser = argparse.ArgumentParser(description="CLI for Ollama + Databricks SQL MCP")
    parser.add_argument("query", nargs="?", default=settings.default_user_query)
    parser.add_argument(
        "--list-tools",
        action="store_true",
        help="List SQL MCP tools and exit",
    )
    args = parser.parse_args()

    if args.list_tools:
        mcp = DatabricksSqlMcpAdapter(settings)
        defs = mcp.list_tool_definitions()
        print(f"\nMCP: {mcp.server_url}\nFound {len(defs)} tool(s):\n")
        for d in defs:
            print(f"  - {d.name}")
            if d.description:
                print(f"      {d.description}")
            print(f"      parameters: {json.dumps(d.parameters_schema)[:400]}...")
        return

    ollama = OllamaAdapter(settings)
    models = ollama.list_models()
    print(f"Ollama: {ollama.base_url} | model: {ollama.model}")
    if models:
        print(f"Available: {', '.join(models[:8])}")

    print(f"\nUser: {args.query}\n")
    agent = create_chat_agent(settings)
    turn = agent.ask(args.query)
    print("\n=== Assistant ===\n")
    print(turn.answer)


if __name__ == "__main__":
    main()
