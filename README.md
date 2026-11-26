# Procrastination Bouncer

MCP-powered academic commitment management system with a deterministic **Commitment Integrity Gate**.

> **AI proposes → MCP validates → Student authorises → Database remembers.**

## Setup (Local Development)

1. Copy `.env.example` to `.env` and set your PostgreSQL `DATABASE_URL` (Supabase PostgreSQL during dev, or any standard PostgreSQL instance).
2. Install Python dependencies into `.venv`:
   ```bash
   uv sync
   ```
3. Run database migrations:
   ```bash
   uv run alembic upgrade head
   ```
4. Start the FastAPI backend:
   ```bash
   uv run uvicorn app.main:app --reload
   ```
5. Verify health: `GET http://localhost:8000/api/health`

## Documentation

- [MCP User Manual (Beginner's Guide)](docs/MCP_USER_MANUAL.md)
- [Database Migration Runbook (Supabase → AWS RDS)](docs/DATABASE_MIGRATION.md)
- [Master Specification](Procrastination_Bouncer_GSD_Specification.md)
