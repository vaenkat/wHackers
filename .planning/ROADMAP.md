# Roadmap: Procrastination Bouncer MVP

## Overview

Build Procrastination Bouncer as a modular monolith in 5 sequential phases, prioritizing the **Commitment Integrity Gate** and a **working end-to-end MCP demonstration** before frontend polish or cloud deployment.

## Phases

- [x] **Phase 1: Backend Foundation** — `uv` project setup, environment-driven `DATABASE_URL` (Supabase PostgreSQL for dev), SQLAlchemy 2.x models, `psycopg` 3, Alembic migrations, seeded demo user, FastAPI `/api/health`.
- [x] **Phase 2: Core Domain Logic & Integrity Gate** — Shared application services (commitments, availability, proposals, deterministic feasibility engine, append-only history), transactional approval/rejection, and all 15 unit tests.
- [x] **Phase 3: MCP Integration & REST API** — Official MCP Python SDK v2 (`MCPServer`) with Streamable HTTP + stdio, 10 MCP tools, 12 FastAPI REST endpoints, MCP Inspector verification, and integration tests.
- [x] **Phase 4: React Dashboard** — Vite + React + TypeScript + Tailwind + shadcn/ui interface for commitments, availability, reschedule proposal review/approval, and chronological history timeline.
- [x] **Phase 5: Integration, E2E Demo & Documentation** — 9-step E2E demo test, persistence/concurrency checks, README + MCP User Manual updates, and optional AWS/Vercel deployment.

## Phase Details

### Phase 1: Backend Foundation
**Goal:** Runnable FastAPI + standard PostgreSQL foundation (backed by Supabase during development) with `psycopg` 3, Alembic migrations, and seeded demo user.
**Exit Criterion:** Backend starts and `alembic upgrade head` succeeds against the configured `DATABASE_URL`.

### Phase 2: Core Domain Logic & Integrity Gate
**Goal:** Deterministic Python feasibility engine and transactional Commitment Integrity Gate decoupled from HTTP/MCP.
**Exit Criterion:** All 15 core domain unit tests pass.

### Phase 3: MCP Integration & REST API
**Goal:** Working MCP server (v2) and FastAPI REST API sharing the same service layer, verified with MCP Inspector.
**Exit Criterion:** A compatible MCP client can create, retrieve, and propose reschedules for commitments, and dashboard API endpoints can approve/reject proposals.

### Phase 4: React Dashboard
**Goal:** Clean academic productivity UI for managing commitments, reviewing AI-proposed reschedules, and inspecting event history.
**Exit Criterion:** Complete demo scenario (DSA/DBMS/Math conflict & recovery) works through dashboard + AI client.

### Phase 5: Integration, E2E Demo & Documentation
**Goal:** End-to-end verification, persistence across restarts, documentation (including the Supabase-to-AWS-RDS `pg_dump`/`pg_restore` migration runbook), and optional cloud deployment when AWS resources are ready.
**Exit Criterion:** All automated tests pass and the demo sequence runs reliably end to end.
