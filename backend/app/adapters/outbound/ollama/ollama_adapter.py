"""Ollama adapter (implements LlmPort)."""

from __future__ import annotations

import logging

import requests
from langchain_ollama import ChatOllama

from app.config.settings import Settings

logger = logging.getLogger(__name__)


def normalize_base_url(host: str) -> str:
    base = host.rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]
    return base


class OllamaAdapter:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._base_url = normalize_base_url(settings.ollama_host)

    @property
    def base_url(self) -> str:
        return self._base_url

    @property
    def model(self) -> str:
        return self._settings.ollama_model

    def get_llm(self) -> ChatOllama:
        return ChatOllama(
            model=self._settings.ollama_model,
            base_url=self._base_url,
            temperature=0,
        )

    def list_models(self) -> list[str]:
        models: list[str] = []
        try:
            resp = requests.get(f"{self._base_url}/api/tags", timeout=10)
            if resp.ok:
                models = [m.get("name", "") for m in resp.json().get("models", [])]
        except requests.RequestException as exc:
            logger.debug("Ollama /api/tags failed: %s", exc)
        if not models:
            try:
                resp = requests.get(f"{self._base_url}/v1/models", timeout=10)
                if resp.ok:
                    models = [m.get("id", "") for m in resp.json().get("data", [])]
            except requests.RequestException as exc:
                logger.debug("Ollama /v1/models failed: %s", exc)
        return models

    def ping(self) -> bool:
        try:
            resp = requests.get(f"{self._base_url}/api/tags", timeout=5)
            return resp.ok
        except requests.RequestException:
            return False
