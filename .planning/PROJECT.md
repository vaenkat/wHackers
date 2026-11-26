# Procrastination Bouncer

## What This Is

Procrastination Bouncer is an MCP-powered academic commitment management system for college students (wHACKiest 2026 — Track 1: Make MCP Matter). It places a deterministic validation layer—the **Commitment Integrity Gate**—between AI assistants and a student's real-world study schedule.

> **AI proposes → MCP validates → Student authorises → Database remembers.**

## Core Value

Prevent AI assistants from silently rescheduling or overwriting missed study sessions without checking real availability, overlapping commitments, and deadline workload capacity.

## Target Users

College students managing multiple subjects, assignments, examinations, and deadlines who use AI assistants to plan and recover from missed study sessions.

## Architecture & Tech Stack

- **Pattern:** Modular monolith (no microservices, no Redis/Kafka/LangChain/LangGraph/vector DBs).
- **Interfaces:**
  1. **MCP Server** (`mcp[cli]` v2, `MCPServer`, Streamable HTTP + stdio) for AI clients.
  2. **REST API** (FastAPI) for the React dashboard.
  - Both interfaces call the same shared Python application service layer.
- **Backend:** Python 3.13 (`uv`), FastAPI, Pydantic v2, SQLAlchemy 2.x, `psycopg` (psycopg 3), Alembic, `pytest`, `httpx`.
- **Database:** PostgreSQL — Supabase-hosted PostgreSQL for temporary development, with AWS RDS PostgreSQL as the future migration/deployment target.
- **Frontend:** React, TypeScript, Vite, Tailwind CSS, shadcn/ui, Radix UI, Lucide React.
- **No backend LLM:** Natural-language reasoning lives in the connected AI client; feasibility is 100% deterministic Python.

## Key Decisions & Ambiguity Resolutions

1. **Separated Proposal Statuses:** `reschedule_proposals` stores `feasibility_status` (`FEASIBLE`, `INFEASIBLE`, `INSUFFICIENT_DATA`) separately from `approval_status` (`PENDING`, `APPROVED`, `REJECTED`, `EXPIRED`).
2. **Capacity Warning Override:** `POST /api/proposals/{id}/approve` accepts `{ "acknowledge_warnings": bool }` and rejects approval if capacity warnings exist without explicit acknowledgement.
3. **Remaining Workload Rule:** For active commitments (`PLANNED`, `IN_PROGRESS`), `remaining_minutes = max(0, estimated_minutes - (actual_minutes or 0))`. Missing effort or availability data returns `INSUFFICIENT_DATA`.
4. **Timezone Handling:** Naive `date`/`start_time`/`end_time` inputs are interpreted in the authenticated user's `users.timezone` and stored in UTC.
5. **Demo Authentication:** Single seeded demo user resolved server-side; arbitrary `user_id` values from AI clients are never trusted.
6. **Database Portability:** Use standard PostgreSQL features only via SQLAlchemy 2.x, `psycopg` 3, and Alembic. Keep `DATABASE_URL` environment-driven, do not use Supabase Auth, Edge Functions, client libraries, or Supabase-specific extensions, and never expose credentials to the frontend.

## Constraints & Out of Scope (MVP)

- Do **not** build: website blocking, mobile app, browser extension, Google Calendar sync, WhatsApp/Telegram, ElevenLabs voice, quizzes/flashcards, RAG/vector DB, financial penalties, or multi-agent orchestration.
- Prioritise the **Commitment Integrity Gate** and a **working end-to-end MCP demonstration** over visual polish.
- Maintain a beginner-friendly MCP User Manual (`docs/MCP_USER_MANUAL.md`) alongside the code.

---
*Initialized from `Procrastination_Bouncer_GSD_Specification.md` on 2026-11-26.*
