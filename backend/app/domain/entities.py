"""Domain entities (framework-agnostic)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class McpToolDef:
    name: str
    description: str
    parameters_schema: dict[str, Any]
