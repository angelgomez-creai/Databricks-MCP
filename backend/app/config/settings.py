"""Application settings loaded from backend/settings.env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent
_ENV_FILES = (_BACKEND_ROOT / "settings.env", _BACKEND_ROOT / ".env")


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


@dataclass(frozen=True)
class Settings:
    databricks_cli_profile: str
    ollama_host: str
    ollama_model: str
    max_agent_recursion: int
    max_poll_attempts: int
    poll_interval_seconds: float
    default_user_query: str
    api_host: str
    api_port: int
    conversations_db_path: Path

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            databricks_cli_profile=_env("DATABRICKS_CLI_PROFILE"),
            ollama_host=_env("OLLAMA_HOST", "http://localhost:11434"),
            ollama_model=_env("OLLAMA_MODEL", "qwen3.5:9b"),
            max_agent_recursion=int(_env("MAX_AGENT_RECURSION", "12") or "12"),
            max_poll_attempts=int(_env("MAX_POLL_ATTEMPTS", "5") or "5"),
            poll_interval_seconds=float(_env("POLL_INTERVAL_SECONDS", "2.0") or "2.0"),
            default_user_query=_env(
                "DEFAULT_USER_QUERY",
                "List the catalogs I have access to, or run a simple query to verify SQL access.",
            ),
            api_host=_env("API_HOST", "127.0.0.1"),
            api_port=int(_env("API_PORT", "8000") or "8000"),
            conversations_db_path=Path(
                _env("CONVERSATIONS_DB_PATH")
                or str(_BACKEND_ROOT / "data" / "conversations.db")
            ),
        )


settings = Settings.from_env()
