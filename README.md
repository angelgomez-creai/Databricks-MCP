# Databricks MCP + Ollama

Application code lives in **`backend/`**, organized as **hexagonal architecture** under `backend/app/`:

```
backend/app/
  domain/              # entities (McpToolDef)
  application/
    ports/             # SqlMcpPort, ChatAgentPort, LlmPort
    services/          # agent_factory (wiring)
  adapters/
    inbound/http/      # FastAPI (POST /ask)
    inbound/cli/       # CLI
    outbound/databricks/   # SQL MCP
    outbound/ollama/       # Ollama
    outbound/langchain/    # LangChain agent + tools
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

Open [http://localhost:5173](http://localhost:5173). The UI shows in-session messages only; each request sends the latest question to `POST /ask` (no server-side conversation memory).

Run the **backend** on port 8000 before using the chat (`python run.py` from repo root).
