# Harness Replay — Full-Stack Verification & Replay Platform

A **Deterministic Harness, Failure-Signature Clustering & LangGraph Replay Platform** with a **FastAPI** backend, **React + Vite** dashboard, **MCP (`MCPServer`)** integration, and **Langfuse** observability.

## Architecture

```text
[React + Vite Dashboard]      [IDE / Agent via MCP]
           |                            |
     HTTP/JSON (/api)              stdio (harness-mcp)
           v                            v
   [FastAPI Backend] ---------> [LangGraph StateGraph]
           |                       |-> baseline_verify (0-cost signature)
           v                       |-> agent_patch (Groq / Gemini + Tavily)
  [SignatureStore (SQLite)]        |-> harness_verify (pytest / g++)
                                   |-> eval_gate (LLM-as-a-Judge + Langfuse)
                                   +-> rollback_node (atomic restore)
```

## Quickstart (Local Full-Stack)

### 1. Backend
```bash
cd projects/harness-replay-mcp
cp .env.example .env
uv sync --dev
uv run harness-api
```
API docs: `http://127.0.0.1:8000/docs`

### 2. Frontend Dashboard
```bash
cd projects/harness-replay-mcp/frontend
npm install
npm run dev
```
Dashboard: `http://localhost:5173`

### 3. Docker Compose (Production Stack)
```bash
docker compose up --build
```

### 4. CLI & MCP Server
```bash
uv run harness-cli verify sample_workspace --cmd "pytest -q"
uv run harness-cli fix sample_workspace "sum_inclusive has an off-by-one bug" --cmd "pytest -q"
uv run harness-mcp
```

## Testing

```bash
uv run ruff check .
uv run pytest -v
```
