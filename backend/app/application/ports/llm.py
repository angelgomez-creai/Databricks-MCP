"""Outbound port: local Ollama LLM access."""

from __future__ import annotations

from typing import Any, Protocol


class LlmPort(Protocol):
    @property
    def base_url(self) -> str: ...

    @property
    def model(self) -> str: ...

    def ping(self) -> bool: ...

    def list_models(self) -> list[str]: ...

    def get_llm(self) -> Any: ...
