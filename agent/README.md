# RetailPulse Agent

A Python AI agent for NovaMart store staff, next to the main RetailPulse app. It answers policy and stock questions by **calling tools**, remembers each conversation, and **pauses for a manager's approval** before it reorders anything. Its stock tool is also available to any AI app over **MCP**.

**Stack:** Python 3.12 · FastAPI · Pydantic · LangGraph · Groq (`gpt-oss-120b`) · PostgreSQL + pgvector · MCP · Docker

```mermaid
flowchart LR
    U[Staff] -->|/chat · /chat/stream| API[FastAPI + guardrails]
    API --> G[LangGraph agent]
    G <--> LLM[Groq]
    G -->|search_policy| DB[(PostgreSQL + pgvector)]
    G -->|check_stock| DB
    G -->|propose_reorder| H{{Pause: manager approves via /approve}}
    H -->|approved| DB
    G <--> CP[(Conversation memory: agent schema)]
    M[Claude Desktop / any MCP client] -->|MCP| S[MCP server: check_stock] --> DB
```

## What it does

| Feature | How |
|---|---|
| **Tools, not guesses** | `search_policy` (vector search over the policy documents), `check_stock`, `propose_reorder`. The model picks tools; the code runs them with validated arguments. |
| **Maths decides, AI describes** | Reorder quantities come from the same formula as the Node app's calculator. The model has no way to choose a number. |
| **Human in the loop** | `propose_reorder` pauses the graph (`interrupt`). A manager approves or rejects through `POST /approve` (`X-Manager-Key`). Approval writes the incoming stock and an audit row in one transaction; a proposal whose stock changed meanwhile is refused as stale, and a version check on the stock row means two approvals at the same moment can't order twice. |
| **Memory** | A LangGraph checkpointer saves every step per `thread_id`, in PostgreSQL (own `agent` schema), so conversations survive restarts. |
| **Streaming** | `POST /chat/stream` sends tool events and text as Server-Sent Events. |
| **Guardrails** | Prompt-injection check before the model; every number in a reply must appear in a tool result, or the response carries a warning. |
| **MCP** | `python -m app.mcp_server` exposes read-only `check_stock` to any MCP client. |
| **Observability** | JSON log lines with a request id, path, status, latency, thread and tools used (never message text). |
| **Evals** | 13 end-to-end cases with the real model and database: tools used, facts present, numbers verified. **13/13** on the last run. |

## Run locally

Needs Python 3.12 and the RetailPulse database (`docker compose up -d` in the repo root).

```bash
cd agent
python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cp .env.example .env   # add GROQ_API_KEY and MANAGER_API_KEY
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000/docs.

| Command | What it does |
|---|---|
| `.venv/bin/pytest -q` | 54 tests with a fake model and database (no key, no Docker needed) |
| `.venv/bin/python -m evals.run` | The evals, against the real model and the local database |
| `.venv/bin/python -m app.mcp_server` | The MCP server over stdio |
| `docker build -t retailpulse-agent .` | The production image (~250 MB of memory in use) |

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness, no database or AI call |
| POST | `/chat` | `{message, thread_id?}` → reply, tools used, pending approval, warnings |
| POST | `/chat/stream` | Same, as Server-Sent Events |
| POST | `/approve` | `{thread_id, approved, note?}` with `X-Manager-Key` |
