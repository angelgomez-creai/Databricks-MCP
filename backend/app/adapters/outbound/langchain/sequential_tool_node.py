"""Tool node that runs each tool_call sequentially (no parallel MCP burst)."""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.prebuilt import ToolNode

logger = logging.getLogger(__name__)


def _tool_call_id(tool_call: Any) -> str:
    if isinstance(tool_call, dict):
        return str(tool_call.get("id", ""))
    return str(getattr(tool_call, "id", ""))


def _tool_call_name(tool_call: Any) -> str:
    if isinstance(tool_call, dict):
        return str(tool_call.get("name", "tool"))
    return str(getattr(tool_call, "name", "tool"))


class SequentialToolNode(ToolNode):
    """Run every tool_call on the last AIMessage sequentially (never parallel MCP).

    The model may plan multiple tool_calls in one turn; this node executes them one at a
    time and returns all ToolMessages together for the next model step.
    """

    def __init__(self, tools: Any) -> None:
        super().__init__(tools, handle_tool_errors=True)

    def invoke(
        self,
        input: Any,
        config: Any | None = None,
        **kwargs: Any,
    ) -> Any:
        if not isinstance(input, dict):
            return super().invoke(input, config=config, **kwargs)

        messages = list(input.get("messages") or [])
        if not messages:
            return {"messages": []}

        last = messages[-1]
        tool_calls = list(getattr(last, "tool_calls", None) or [])
        if not tool_calls or not isinstance(last, AIMessage):
            return super().invoke(input, config=config, **kwargs)

        prior = messages[:-1]
        collected: list[ToolMessage] = []

        logger.info("Sequential tool node: running %s tool(s) one by one", len(tool_calls))
        for idx, tool_call in enumerate(tool_calls):
            single_ai = AIMessage(
                content=last.content if idx == 0 else "",
                tool_calls=[tool_call],
            )
            try:
                chunk = super().invoke(
                    {"messages": [*prior, single_ai]},
                    config=config,
                    **kwargs,
                )
                chunk_messages = chunk.get("messages") or []
                if chunk_messages:
                    collected.extend(chunk_messages)
                else:
                    raise RuntimeError("tool node returned no ToolMessage")
            except Exception as exc:
                logger.warning(
                    "Tool %s failed: %s",
                    _tool_call_name(tool_call),
                    exc,
                )
                collected.append(
                    ToolMessage(
                        content=f"Error: {exc}",
                        tool_call_id=_tool_call_id(tool_call),
                        name=_tool_call_name(tool_call),
                    )
                )

        return {"messages": collected}
