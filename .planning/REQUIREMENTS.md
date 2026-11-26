# Requirements: Procrastination Bouncer MVP

Defined from `Procrastination_Bouncer_GSD_Specification.md`.

## Functional Requirements

### Commitment Management (FR-01)
- [ ] **FR-01.1**: Create, retrieve (single & filtered by date/subject/status), and update commitments with `PLANNED`, `IN_PROGRESS`, `COMPLETED`, `MISSED`, `CANCELLED` statuses.
- [ ] **FR-01.2**: Track `version`, `created_at`, `updated_at`, `estimated_minutes` (> 0), `actual_minutes` (nullable), `priority`, `scheduled_start`, `scheduled_end`, and `deadline`.
- [ ] **FR-01.3**: Record progress/outcomes (`IN_PROGRESS`, `COMPLETED`, `MISSED`) while preserving completed and missed records in history.

### Student Availability (FR-02)
- [ ] **FR-02.1**: Store manual study availability intervals in UTC with multiple intervals per day supported.
- [ ] **FR-02.2**: Retrieve availability over a date range; convert naive local inputs using `users.timezone`.

### Rescheduling Proposals (FR-03)
- [ ] **FR-03.1**: Create reschedule proposals (`commitment_id`, `proposed_start`, `proposed_end`, `reason`, `original_version`, `feasibility_status`, `approval_status`, `evaluation_result`, `expires_at`).
- [ ] **FR-03.2**: Creating a proposal must never mutate the original commitment.

### Deterministic Feasibility Engine (FR-04)
- [ ] **FR-04.1**: Check availability conflict (proposed slot within declared study availability).
- [ ] **FR-04.2**: Check commitment overlap (proposed slot does not overlap another active commitment).
- [ ] **FR-04.3**: Calculate deadline workload capacity (`remaining_workload_minutes`, `available_capacity_minutes`, `workload_slack_minutes`).
- [ ] **FR-04.4**: Check invalid scheduling (past start time, `end <= start`, study-time limits).
- [ ] **FR-04.5**: Return `INSUFFICIENT_DATA` when effort or availability data is missing; distinguish hard conflicts from capacity warnings.

### Commitment Integrity Gate (FR-05)
- [ ] **FR-05.1**: Enforce `retrieve -> propose -> evaluate -> review -> explicit approve/reject -> apply -> append event`.
- [ ] **FR-05.2**: Reject approval if proposal is already rejected, expired, infeasible under hard constraints, commitment missing, or `original_version` is stale.
- [ ] **FR-05.3**: Require explicit `acknowledge_warnings` before approving proposals with capacity warnings.

### Commitment History (FR-06)
- [ ] **FR-06.1**: Append-only `commitment_events` table recording `COMMITMENT_CREATED`, `COMMITMENT_UPDATED`, `SESSION_STARTED`, `PROGRESS_RECORDED`, `COMMITMENT_COMPLETED`, `COMMITMENT_MISSED`, `RESCHEDULE_PROPOSED`, `RESCHEDULE_EVALUATED`, `RESCHEDULE_APPROVED`, `RESCHEDULE_REJECTED`.
- [ ] **FR-06.2**: Every event records `id`, `commitment_id`, `user_id`, `event_type`, `actor` (`USER`, `AI_CLIENT`, `SYSTEM`), `event_data` (JSONB), and `created_at`.

## MCP & API Requirements

- [ ] **MCP-01**: Implement MCP server using official Python MCP SDK v2 (`MCPServer`) with Streamable HTTP and stdio support.
- [ ] **MCP-02**: Expose all 10 domain tools (`create_commitment`, `get_commitments`, `get_commitment`, `get_availability`, `set_availability`, `propose_reschedule`, `check_schedule_feasibility`, `get_proposal`, `record_outcome`, `get_commitment_history`) backed by the shared service layer.
- [ ] **MCP-03**: Verify all MCP tools in MCP Inspector and with at least one compatible AI host.
- [ ] **API-01**: Expose all 12 FastAPI REST endpoints under `/api/*` with Pydantic v2 schemas and server-side user scoping.

## Frontend & Demo Requirements

- [ ] **UI-01**: React + TypeScript + Vite + Tailwind + shadcn/ui dashboard showing today's commitments, upcoming deadlines, pending proposals, completed/missed items, workload summary, and feasibility warnings.
- [ ] **UI-02**: Commitment management, manual availability management, proposal review (with warning override checkbox and hard-conflict approval lock), and chronological history timeline.
- [ ] **DB-01**: Connect to Supabase-hosted PostgreSQL during development via environment-driven `DATABASE_URL` and `psycopg` 3 (`postgresql+psycopg://...`).
- [ ] **DB-02**: Manage all schema changes exclusively via Alembic migrations using standard PostgreSQL features only (no Supabase Auth, Edge Functions, client libraries, APIs, or Supabase-specific extensions).
- [ ] **DB-03**: Ensure zero code changes are required to switch `DATABASE_URL` to AWS RDS PostgreSQL or any standard PostgreSQL instance.
- [ ] **DB-04**: Document Supabase-to-AWS-RDS migration via `pg_dump` / `pg_restore` (`docs/DATABASE_MIGRATION.md`), and keep credentials out of Git and frontend code.
- [ ] **TEST-01**: Pass all 15 unit tests, 8 integration tests, and the 9-step E2E demo scenario.
- [ ] **DOC-01**: Provide beginner-friendly MCP User Manual (`docs/MCP_USER_MANUAL.md`), `.env.example`, and `README.md`.

## Traceability

| Requirement Group | Phase | Status |
| :--- | :--- | :--- |
| DB Schema, Config, Health (`DB-01`..`DB-03`) | Phase 1 | Pending |
| FR-01 through FR-06, Unit Tests | Phase 2 | Pending |
| MCP-01..03, API-01, Integration Tests | Phase 3 | Pending |
| UI-01, UI-02 | Phase 4 | Pending |
| TEST-01 (E2E), DOC-01, `DB-04`, Deployment | Phase 5 | Pending |
