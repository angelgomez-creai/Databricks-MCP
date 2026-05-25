"""
FastAPI inbound adapter.

For MLflow / Databricks Model Serving, see backend/agent.py (separate path).
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.adapters.inbound.http.schemas import AskRequest, AskResponse, HealthResponse
from app.adapters.outbound.databricks.sql_mcp_adapter import DatabricksSqlMcpAdapter
from app.adapters.outbound.memory.in_memory_adapter import InMemoryConversationAdapter
from app.adapters.outbound.ollama.ollama_adapter import OllamaAdapter
from app.application.ports.chat_agent import ChatAgentPort
from app.application.ports.llm import LlmPort
from app.application.ports.sql_mcp import SqlMcpPort
from app.application.services.agent_factory import create_chat_agent_async
from app.application.services.chat_service import ChatService
from app.config.settings import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_agent: ChatAgentPort | None = None
_chat_service: ChatService | None = None
_ollama: LlmPort | None = None
_mcp: SqlMcpPort | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _agent, _chat_service, _ollama, _mcp
    _ollama = OllamaAdapter(settings)
    _mcp = DatabricksSqlMcpAdapter(settings)
    _agent = await create_chat_agent_async(settings, _ollama, _mcp)
    memory = InMemoryConversationAdapter()
    _chat_service = ChatService(_agent, memory)
    logger.info("API started: model=%s", _ollama.model)
    yield
    _agent = None
    _chat_service = None
    _ollama = None
    _mcp = None


app = FastAPI(
    title="Databricks SQL MCP + Ollama",
    description="Chat endpoint with per-session conversation memory.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    ollama_ok = _ollama.ping() if _ollama else False
    mcp_ok = _mcp.ping() if _mcp else False
    return HealthResponse(
        ollama=ollama_ok,
        databricks_mcp=mcp_ok,
        ollama_model=settings.ollama_model,
        workspace_host=_mcp.workspace_host if _mcp else "",
    )


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest) -> AskResponse:
    if _chat_service is None:
        raise HTTPException(status_code=503, detail="Agent not initialized")
    try:
        logger.info("Ask session_id=%s query_len=%s", body.session_id, len(body.query))
        answer = _chat_service.handle(body.session_id, body.query)
    except Exception as exc:
        logger.exception("Ask failed session_id=%s", body.session_id)
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return AskResponse(answer=answer)
