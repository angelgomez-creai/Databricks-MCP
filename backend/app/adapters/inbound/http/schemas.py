from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    query: str = Field(..., min_length=1, description="User question or instruction")
    session_id: int = Field(..., description="Client session identifier for conversation grouping")


class AskResponse(BaseModel):
    answer: str


class HealthResponse(BaseModel):
    ollama: bool
    databricks_mcp: bool
    ollama_model: str
    workspace_host: str
