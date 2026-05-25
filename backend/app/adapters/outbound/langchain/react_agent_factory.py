"""Build a ReAct graph with a sequential tools node (explicit wiring)."""

from __future__ import annotations

from typing import Annotated, Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import SystemMessage
from langchain_core.tools import BaseTool
from langgraph.graph import StateGraph, START
from langgraph.graph.message import add_messages
from langgraph.prebuilt import tools_condition
from typing_extensions import TypedDict

from app.adapters.outbound.langchain.sequential_tool_node import SequentialToolNode


class _AgentState(TypedDict):
    messages: Annotated[list, add_messages]


def build_react_agent(
    llm: BaseChatModel,
    tools: list[BaseTool],
    system_prompt: str,
) -> Any:
    """ReAct loop: agent -> tools (sequential MCP) -> agent -> ..."""

    def agent_node(state: _AgentState, config: Any = None) -> dict:
        messages = list(state["messages"])
        if not messages or not isinstance(messages[0], SystemMessage):
            messages = [SystemMessage(content=system_prompt), *messages]
        response = llm.invoke(messages, config)
        return {"messages": [response]}

    tool_node = SequentialToolNode(tools)

    builder = StateGraph(_AgentState)
    builder.add_node("agent", agent_node)
    builder.add_node("tools", tool_node)
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    return builder.compile()
