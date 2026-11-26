# Procrastination Bouncer

MCP-powered academic commitment management system with a deterministic **Commitment Integrity Gate**.

> **AI proposes → MCP validates → Student authorises → Database remembers.**

## Architecture

- **Modular Monolith:** FastAPI REST API (`/api/*`) + Official MCP Python SDK v2 (`MCPServer` at `/mcp` via Streamable HTTP and `stdio`), both backed by a shared deterministic Python service layer.
- **Database:** Standard PostgreSQL via SQLAlchemy 2.x, `psycopg` 3, and Alembic (Supabase PostgreSQL for development; AWS RDS PostgreSQL as the future migration target).
- **Frontend:** React, TypeScript, Vite, Tailwind CSS, and Lucide icons (`frontend/`).

## Setup & Running Locally

### 1. Backend + MCP Server
1. Copy `.env.example` to `.env` and set your PostgreSQL `DATABASE_URL` (with `?sslmode=require` for Supabase).
2. Install Python dependencies into `.venv`:
   ```bash
   uv sync
   ```
3. Run database migrations:
   ```bash
   uv run alembic upgrade head
   ```
4. Start the FastAPI + Streamable HTTP MCP server:
   ```bash
   uv run uvicorn app.main:app --reload
   ```
   - Health check: `GET http://127.0.0.1:8000/api/health`
   - Streamable HTTP MCP endpoint: `http://127.0.0.1:8000/mcp`
   - Optional stdio MCP mode: `uv run python -m app.mcp.server`

### 2. React Dashboard
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 3. Testing with MCP Inspector
```bash
npx @modelcontextprotocol/inspector --cli http://127.0.0.1:8000/mcp --transport http --method tools/list
```
Or launch the interactive UI:
```bash
npx @modelcontextprotocol/inspector
```
*(Select **Streamable HTTP** and connect to `http://127.0.0.1:8000/mcp`.)*

### 4. Automated Tests
```bash
uv run pytest -v
```

## Documentation

- [MCP User Manual (Beginner's Guide)](docs/MCP_USER_MANUAL.md)
- [Database Migration Runbook (Supabase → AWS RDS)](docs/DATABASE_MIGRATION.md)
- [Security & Database Isolation](docs/SECURITY.md)
- [Master Specification](Procrastination_Bouncer_GSD_Specification.md)
