# Databricks MCP + Ollama

Application code lives in **`backend/`**, organized as **hexagonal architecture** under `backend/app/`:

```
backend/app/
  domain/              # entities (McpToolDef, ChatMessage)
  application/
    ports/             # SqlMcpPort, ChatAgentPort, ConversationMemoryPort, LlmPort
    services/          # agent_factory, chat_service (session memory + agent)
  adapters/
    inbound/http/      # FastAPI (POST /ask)
    inbound/cli/       # CLI
    outbound/databricks/   # SQL MCP
    outbound/ollama/       # Ollama
    outbound/langchain/    # LangChain agent + tools
    outbound/memory/       # In-memory conversation store
  config/              # settings.env loader
```

`agent.py` at `backend/` root remains the separate MLflow deployment path.

## Setup

```powershell
cd backend
copy settings.env.example settings.env
# edit settings.env
pip install -r requirements.txt
```

Or from repo root (venv at root):

```powershell
.\.venv\Scripts\pip.exe install -r backend\requirements.txt
```

## Run API

From **`backend/`**:

```powershell
cd backend
python main.py
```

From **repo root**:

```powershell
python run.py
```

## CLI

```powershell
cd backend
python test_ollama_sql_mcp.py "What tables are in samples?"
python test_ollama_sql_mcp.py --list-tools
```

`agent.py` in `backend/` is the separate MLflow / Databricks Model Serving agent.

## Frontend (React chat)

```powershell
cd frontend
copy .env.example .env
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). The UI keeps messages for display; each `POST /ask` sends `{ query, session_id }`. The backend loads prior user/assistant turns for that `session_id`, passes the full transcript to the agent, then stores the new turn.

- **Clear** in the UI resets the local transcript and generates a new `session_id` (new server-side thread).
- Conversation memory is **in-memory** on the API process and is lost when the backend restarts.

Run the **backend** on port 8000 before using the chat (`python run.py` from repo root).
