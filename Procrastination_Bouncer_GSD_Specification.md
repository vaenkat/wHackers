# PROCRASTINATION BOUNCER

## Master Product & Engineering Specification

**Project:** Procrastination Bouncer\
**Track:** wHACKiest 2026 --- Track 1: Make MCP Matter\
**Core feature:** Commitment Integrity Gate\
**Product category:** MCP-powered anti-procrastination and academic
commitment management\
**Target users:** College students managing multiple subjects,
assignments, examinations and deadlines.

------------------------------------------------------------------------

# 1. Product Vision

## 1.1 Problem

Students frequently create study schedules but struggle to maintain
them. When a student misses a study session, they often move it to
another day without considering how this affects other commitments,
remaining workload or upcoming deadlines. Repeated rescheduling creates
unrealistic schedules and hides the actual impact of procrastination.

## 1.2 Solution

Procrastination Bouncer is an MCP-powered commitment management system
that allows AI assistants to interact with a student's persistent
academic commitments while enforcing deterministic schedule-feasibility
checks.

The AI assistant interprets requests, reasons about alternatives and
communicates with the student. The MCP server manages persistent state,
validates proposed changes, checks workload feasibility and records
commitment history.

> **AI proposes → MCP validates → Student authorises → Database
> records.**

## 1.3 Product Positioning

Procrastination Bouncer is not: - A generic AI chatbot or conventional
to-do list. - An AI-powered calendar clone. - A website or application
blocker. - A system that forces students to study. - An AI model that
independently decides whether a student has completed work.

It is an accountability and validation layer between AI-generated plans
and real-world academic commitments.

------------------------------------------------------------------------

# 2. Core Differentiator --- Commitment Integrity Gate

The Commitment Integrity Gate is the central feature and must receive
the highest development priority.

Its purpose is to prevent an AI assistant from silently applying a
proposed commitment change without checking its feasibility.

## Example Scenario

A student has: - DSA: Monday, 6 PM--8 PM. - DBMS: Tuesday, 6 PM--8 PM. -
Mathematics: Wednesday, 5 PM--7 PM. - DSA deadline: Thursday.

The student misses Monday's DSA session and asks an AI assistant: "Move
my DSA session to Tuesday evening."

The AI calls the MCP rescheduling tool. The server: 1. Retrieves the
original commitment. 2. Checks the student's availability. 3. Checks
existing commitments. 4. Calculates remaining workload and available
capacity before the deadline. 5. Evaluates the proposed schedule. 6.
Returns a structured feasibility result.

If the proposal conflicts with Tuesday's DBMS session, the server flags
the conflict. The AI explains the issue and proposes alternatives. The
student reviews and approves a recovery plan.

The original commitment is retained. The approved change is recorded as
a new event.

### Important Behaviour

-   The server must never silently overwrite the original commitment.
-   A proposed reschedule is not an approved reschedule.
-   A rejected or infeasible proposal must not modify the active
    commitment.

------------------------------------------------------------------------

# 3. Functional Requirements

## FR-01: Commitment Management

Users must be able to create and manage academic commitments.

Each commitment must support: - Title - Subject - Description
(optional) - Scheduled start time - Scheduled end time - Estimated
effort in minutes - Deadline - Priority - Status - Creation timestamp -
Last updated timestamp - Version number

Supported statuses: `PLANNED`, `IN_PROGRESS`, `COMPLETED`, `MISSED`,
`CANCELLED`.

Users must be able to create commitments, retrieve all or a specific
commitment, filter by date/subject/status, record progress, and mark
commitments completed or missed. Completed and missed commitments remain
available in historical records.

## FR-02: Student Availability

The system must maintain user-defined study availability.

For the MVP: - Availability is entered manually. - Availability is
associated with a specific date and time interval. - Multiple
availability intervals per day are supported. - Store timestamps in
UTC. - Display times in the user's local timezone.

Do not integrate Google Calendar in the initial MVP.

## FR-03: Rescheduling Proposals

A proposal must contain: - Commitment ID - Original scheduled time -
Proposed start time - Proposed end time - Reason for rescheduling -
Proposal creation timestamp - Feasibility status - Approval status

Supported proposal statuses: `PENDING`, `FEASIBLE`, `INFEASIBLE`,
`APPROVED`, `REJECTED`, `EXPIRED`.

Creating a proposal must **not** immediately modify the original
commitment.

## FR-04: Feasibility Engine

Implement a deterministic Python-based feasibility engine. Do not use an
LLM to calculate feasibility.

The engine must check: 1. **Availability conflict:** Is the proposed
session within declared study availability? 2. **Commitment overlap:**
Does the proposed session overlap another active commitment? 3.
**Deadline feasibility:** Can remaining estimated workload fit into
available study capacity before relevant deadlines? 4. **Invalid
scheduling:** Is the proposed time in the past? Is the end time after
the start time? Does the proposal violate configured study-time limits?

### Workload Calculation

**Remaining workload** = Sum of remaining estimated minutes for active
commitments due by a deadline.

**Available capacity** = Total declared study availability between the
current time and the deadline, minus time occupied by other active
commitments.

**Workload slack** = Available capacity − Remaining workload.

Interpretation: - Positive slack: capacity exists. - Zero slack: no
spare capacity remains. - Negative slack: workload is infeasible under
current availability assumptions.

Distinguish: - **Hard conflicts:** overlapping commitments, unavailable
periods and invalid times. - **Capacity warnings:** insufficient
remaining study time.

Return: - `is_feasible` - `status` - `conflicts` - `warnings` -
`remaining_workload_minutes` - `available_capacity_minutes` -
`workload_slack_minutes` - `explanation`

Do not generate alternative schedules inside the feasibility engine. It
evaluates proposals; the AI generates alternatives.

### Estimation Rules

-   Use user-provided estimated effort.
-   Use user-reported progress.
-   Do not infer that a calendar block was completed merely because its
    scheduled time passed.
-   If effort or availability data is missing, return
    `INSUFFICIENT_DATA` rather than claiming the schedule is feasible.

## FR-05: Commitment Integrity Gate

Enforce this state transition: 1. Existing commitment is retrieved. 2.
Reschedule proposal is created. 3. Feasibility is evaluated. 4. Results
are returned to the AI. 5. Student reviews the proposal. 6. Student
explicitly approves or rejects it. 7. Approved change is applied. 8. An
event is appended to commitment history.

Approval must be an explicit user action. For the MVP, use a dashboard
approval/rejection interface. Do not rely solely on an AI assistant
saying that the student approved a change.

Reject approval when: - The proposal is already rejected. - The proposal
has expired. - The commitment no longer exists. - The proposal was
evaluated against a stale commitment version. - The proposal is
infeasible under hard constraints.

If capacity warnings exist, require the user to explicitly acknowledge
them before allowing an override.

## FR-06: Commitment History

Maintain an append-only application-level event history.

Record: - `COMMITMENT_CREATED` - `COMMITMENT_UPDATED` -
`SESSION_STARTED` - `PROGRESS_RECORDED` - `COMMITMENT_COMPLETED` -
`COMMITMENT_MISSED` - `COMMITMENT_CANCELLED` - `RESCHEDULE_PROPOSED` -
`RESCHEDULE_EVALUATED` - `RESCHEDULE_APPROVED` - `RESCHEDULE_REJECTED`

Every event records: - Event ID - Commitment ID - User ID - Event type -
Actor (`USER`, `AI_CLIENT` or `SYSTEM`) - Event timestamp - Structured
event data - Relevant commitment version

Never delete previous commitment events during ordinary updates. This is
an auditable event history, not a claim of cryptographic tamper-proof
storage.

------------------------------------------------------------------------

# 4. MCP Requirements

Implement a real MCP server using the official Python MCP SDK. MCP is a
core product requirement, not an optional integration.

## 4.1 MCP Tools

### `create_commitment`

Creates a commitment.

Input: `title`, `subject`, optional `description`, `scheduled_start`,
`scheduled_end`, `estimated_minutes`, `deadline`, `priority`.

Output: `commitment_id`, `status`, `created_at`.

### `get_commitments`

Input: optional `start_date`, `end_date`, `subject`, `status`.

Output: list of matching commitments.

### `get_commitment`

Input: `commitment_id`.

Output: full commitment details and current version.

### `get_availability`

Input: `start_date`, `end_date`.

Output: available intervals.

### `set_availability`

Input: `date`, `start_time`, `end_time`.

Output: availability record.

### `propose_reschedule`

Input: `commitment_id`, `proposed_start`, `proposed_end`, `reason`.

Output: `proposal_id`, feasibility status, conflicts, warnings, workload
metrics and explanation.

This tool must not apply the change.

### `check_schedule_feasibility`

Input: `commitment_id`, `proposed_start`, `proposed_end`.

Output: structured feasibility result. Must not modify state.

### `get_proposal`

Input: `proposal_id`.

Output: proposal details and evaluation.

### `record_outcome`

Input: `commitment_id`, `outcome`, optional `actual_minutes`, optional
`notes`.

Supported outcomes: `IN_PROGRESS`, `COMPLETED`, `MISSED`.

Output: updated status and event ID.

### `get_commitment_history`

Input: `commitment_id`.

Output: chronologically ordered event records.

### `start_commitment`

Input: `commitment_id`.

Output: updated commitment (`PLANNED` → `IN_PROGRESS`, idempotent).

### `complete_commitment`

Input: `commitment_id`, optional `actual_minutes`, optional `note`.

Output: updated commitment (`IN_PROGRESS` or `PLANNED` → `COMPLETED`, idempotent).

### `cancel_commitment`

Input: `commitment_id`, `reason`.

Output: updated commitment (`CANCELLED`) with `COMMITMENT_CANCELLED` event.

### `update_commitment`

Input: `commitment_id`, optional `title`, `subject`, `description`, `priority`, `estimated_minutes`, `deadline`.

Output: updated commitment. Scheduled time changes must use `propose_reschedule`.

### `get_daily_status`

Input: none.

Output: `local_date`, `timezone`, `is_first_check_today`, `reminder_message` (on first check of local day), `scheduled_today`, `due_today`, `overdue_unfinished`, `counts`, `workload_summary`.

## 4.2 Approval Interface

For the MVP, approval and rejection are handled through authenticated
dashboard endpoints. The dashboard calls the same application service
layer used by MCP tools.

Optional future MCP tools: `approve_reschedule`, `reject_reschedule`.
Implement only if the MCP host supports a reliable human-confirmation
workflow.

## 4.3 MCP Implementation Requirements

-   Use the official MCP Python SDK v2.
-   Use `MCPServer` and the current v2 API.
-   Use Streamable HTTP for hosted connections.
-   Support stdio for local development if practical.
-   Provide clear tool descriptions and typed parameters.
-   Return structured outputs wherever supported.
-   Handle invalid tool arguments gracefully.
-   Never expose unrestricted database operations as MCP tools.
-   MCP handlers must call the shared application service layer.
-   Test using MCP Inspector.

------------------------------------------------------------------------

# 5. System Architecture

## 5.1 Architectural Pattern

Use a **modular monolith**. Do not implement microservices.

Expose two interfaces: 1. MCP interface for AI clients. 2. REST API for
the React dashboard.

Both interfaces call the same application services.

## 5.2 Components

### AI Client

-   Any compatible MCP host.
-   Interprets student requests.
-   Calls MCP tools.
-   Explains validation results.
-   Generates alternative study plans.
-   Does not directly modify the database.

### MCP Interface

-   Official Python MCP SDK v2.
-   Exposes academic commitment tools.
-   Uses Streamable HTTP for deployment.

### Backend

-   Python 3.13
-   FastAPI
-   Pydantic v2
-   SQLAlchemy 2.x
-   psycopg (psycopg 3) PostgreSQL driver

Responsibilities: input validation, commitment management, proposal
management, feasibility calculations, approval validation and event
history.

### Database

-   PostgreSQL (standard PostgreSQL features only).
-   Supabase-hosted PostgreSQL for temporary development.
-   Amazon RDS for PostgreSQL as the future hosted deployment/migration
    target.
-   Environment-driven `DATABASE_URL` (no Supabase Auth, Edge
    Functions, Supabase client libraries, or Supabase-specific
    extensions).

### Frontend

-   React, TypeScript, Vite, Tailwind CSS, shadcn/ui and Lucide icons.

### Hosting

-   AWS EC2 for Python backend.
-   Amazon RDS for PostgreSQL.
-   Vercel for frontend if convenient.

Deployment is secondary to a fully functional local MVP.

------------------------------------------------------------------------

# 6. Database Design

Implement the following tables.

## 6.1 `users`

  Field            Type / Constraint
  ---------------- -------------------
  `id`             UUID, primary key
  `email`          Unique
  `display_name`   String
  `timezone`       String
  `created_at`     Timestamp

## 6.2 `commitments`

  Field                 Type / Constraint
  --------------------- -------------------
  `id`                  UUID, primary key
  `user_id`             Foreign key
  `title`               String
  `subject`             String
  `description`         Text
  `scheduled_start`     Timestamp
  `scheduled_end`       Timestamp
  `deadline`            Timestamp
  `estimated_minutes`   Integer
  `actual_minutes`      Integer, nullable
  `priority`            Enum
  `status`              Enum
  `version`             Integer
  `created_at`          Timestamp
  `updated_at`          Timestamp

## 6.3 `availability`

  Field               Type / Constraint
  ------------------- -------------------
  `id`                UUID, primary key
  `user_id`           Foreign key
  `available_start`   Timestamp
  `available_end`     Timestamp
  `created_at`        Timestamp

## 6.4 `reschedule_proposals`

  Field                  Type / Constraint
  ---------------------- -------------------
  `id`                   UUID, primary key
  `commitment_id`        Foreign key
  `user_id`              Foreign key
  `original_version`     Integer
  `proposed_start`       Timestamp
  `proposed_end`         Timestamp
  `reason`               Text
  `feasibility_status`   Enum
  `approval_status`      Enum
  `evaluation_result`    JSONB
  `created_at`           Timestamp
  `updated_at`           Timestamp
  `expires_at`           Timestamp

## 6.5 `commitment_events`

  Field             Type / Constraint
  ----------------- -------------------
  `id`              UUID, primary key
  `commitment_id`   Foreign key
  `user_id`         Foreign key
  `event_type`      Enum
  `actor`           Enum
  `event_data`      JSONB
  `created_at`      Timestamp

## 6.6 `daily_status_checks`

  Field              Type / Constraint
  ------------------ -------------------
  `id`               UUID, primary key
  `user_id`          Foreign key (unique with `local_date`)
  `local_date`       Date
  `timezone`         String
  `first_checked_at` Timestamp

## 6.7 Database Constraints

-   Use UUID primary keys.
-   Use foreign key constraints.
-   Index `user_id`, `commitment_id`, `scheduled_start`, `deadline` and
    proposal status.
-   Enforce positive estimated durations.
-   Enforce valid time intervals.
-   Use database transactions for commitment approval and event
    insertion.
-   Use optimistic concurrency through commitment version numbers.
-   Preserve historical events.

Use Alembic for database migrations.

------------------------------------------------------------------------

# 7. REST API Requirements

  Method   Endpoint                          Purpose
  -------- --------------------------------- --------------------------
  GET      `/api/health`                     Health check
  GET      `/api/commitments`                List commitments
  POST     `/api/commitments`                Create commitment
  GET      `/api/commitments/{id}`           Retrieve commitment
  GET      `/api/commitments/{id}/history`   Retrieve event history
  GET      `/api/availability`               Retrieve availability
  POST     `/api/availability`               Create availability
  POST     `/api/proposals`                  Create/evaluate proposal
  GET      `/api/proposals/{id}`             Retrieve proposal
  POST     `/api/proposals/{id}/approve`     Approve proposal
  POST     `/api/proposals/{id}/reject`      Reject proposal
  POST     `/api/commitments/{id}/outcome`   Record progress/outcome

Use Pydantic request and response schemas, appropriate HTTP status codes
and consistent error responses.

------------------------------------------------------------------------

# 8. Frontend Requirements

The dashboard should look like a modern academic productivity
application, not a generic AI chatbot. Avoid excessive gradients,
glowing AI effects, unnecessary animations and generic AI-themed
visuals.

## 8.1 Dashboard

Display: - Today's commitments. - Upcoming deadlines. - Pending
reschedule proposals. - Completed and missed commitments. - Workload
summary. - Feasibility warnings.

## 8.2 Commitment Management

Users can create commitments, edit details, view scheduled sessions,
mark sessions completed or missed, and view commitment status.

## 8.3 Reschedule Interface

Display: - Original commitment. - Proposed schedule. - Feasibility
status. - Conflicting commitments. - Workload impact. - Warnings and
explanation.

Provide Approve and Reject buttons.

If a capacity warning exists, show an explicit override acknowledgement
before approval. If hard constraints are violated, disable approval.

## 8.4 History Interface

Display a chronological event timeline.

Example: - Monday 6 PM --- Commitment created. - Monday 8 PM ---
Commitment marked missed. - Monday 8:15 PM --- Reschedule proposed. -
Monday 8:15 PM --- Proposal evaluated as infeasible. - Monday 8:30 PM
--- Alternative proposal approved.

The original event must remain visible.

## 8.5 Design Requirements

-   Responsive desktop-first layout.
-   Consistent typography.
-   Clear information hierarchy.
-   Neutral background with restrained accent colours.
-   Visible status labels.
-   Accessible controls.
-   Loading, empty and error states.
-   No inert buttons.

------------------------------------------------------------------------

# 9. Authentication and Security

Security must not be postponed entirely because this is an MVP.

## MVP Authentication

Use a single seeded demo user initially if necessary.

The backend must derive the active user from server-side authentication
or a controlled demo-session mechanism. Do not trust arbitrary `user_id`
values supplied by an AI client.

All database queries must be scoped to the authenticated user.

## Production Requirements

-   JWT-based authentication.
-   Password hashing if email/password authentication is used.
-   Server-side user isolation.
-   Secure secret management.
-   HTTPS for hosted MCP connections.
-   CORS restrictions.
-   Input validation.
-   SQL injection protection through SQLAlchemy parameterisation.
-   Rate limiting for public endpoints.
-   No database credentials in frontend code.
-   No secrets committed to GitHub.

For AWS: - Keep RDS private whenever possible. - Allow database
connections only from the backend security group. - Store secrets in
environment variables or AWS Secrets Manager. - Never expose the
PostgreSQL port publicly.

------------------------------------------------------------------------

# 10. Tech Stack and Dependencies

## Backend

-   Python 3.13
-   Official MCP Python SDK v2 (`mcp[cli]`)
-   FastAPI
-   Uvicorn
-   Pydantic v2
-   SQLAlchemy 2.x
-   psycopg (psycopg 3)
-   Alembic
-   pytest
-   httpx

Use uv for dependency management.

## Frontend

-   React
-   TypeScript
-   Vite
-   Tailwind CSS
-   shadcn/ui
-   Radix UI
-   Lucide React
-   TanStack Query (optional)

## Infrastructure

-   PostgreSQL (Supabase for development; Amazon RDS for future hosted deployment)
-   Amazon EC2
-   Vercel
-   GitHub

Do not add Redis, Kafka, LangChain, LangGraph, vector databases or
separate microservices for the MVP.

Do not integrate an external LLM API into the backend. The connected AI
client handles natural-language reasoning.

------------------------------------------------------------------------

# 11. Testing Requirements

Testing the Commitment Integrity Gate is more important than building
additional features.

## Unit Tests

Test: 1. Valid commitment creation. 2. Invalid commitment duration. 3.
Proposed session within availability. 4. Proposed session outside
availability. 5. Overlapping commitments. 6. Insufficient workload
capacity. 7. Feasible reschedule. 8. Infeasible reschedule. 9. Missing
workload information. 10. Rejected proposal leaves original commitment
unchanged. 11. Approval updates commitment. 12. Approval appends a
history event. 13. Stale proposal version is rejected. 14. Duplicate
approval is rejected. 15. User cannot access another user's commitment.

## Integration Tests

-   MCP tool successfully creates a commitment.
-   MCP tool retrieves commitments.
-   MCP tool proposes a reschedule.
-   MCP returns structured feasibility information.
-   Dashboard can approve a feasible proposal.
-   Approval updates the database.
-   History remains consistent.
-   API and MCP return the same underlying state.

## End-to-End Test

1.  Create three commitments.
2.  Create student availability.
3.  Mark one commitment as missed.
4.  Request a reschedule.
5.  Confirm that the feasibility engine detects the conflict.
6.  Generate an alternative proposal.
7.  Approve the feasible alternative.
8.  Verify that the original commitment remains in history.
9.  Retrieve the updated state through MCP.

------------------------------------------------------------------------

# 12. MVP Demonstration Scenario

The demo must show the product's central differentiator in action.

### Initial State

Student has: - DSA session on Monday, 6 PM--8 PM. - DBMS session on
Tuesday, 6 PM--8 PM. - Mathematics session on Wednesday, 5 PM--7 PM. -
DSA deadline on Thursday.

Student availability is configured.

### Action 1: Missed Commitment

Mark Monday's DSA session as missed.

### Action 2: AI Request

Student tells the connected AI:

> "I missed DSA yesterday. Move it to Tuesday evening."

### Action 3: MCP Interaction

AI invokes `propose_reschedule`.

### Action 4: Validation

The MCP server detects the DBMS conflict and evaluates workload
capacity.

### Action 5: AI Negotiation

The AI explains the conflict and proposes a different time.

### Action 6: Approval

The student approves the alternative through the dashboard.

### Action 7: Persistence

The server updates the commitment and records the approved amendment.

### Action 8: History Verification

Display the original commitment and all subsequent events.

This sequence must work reliably without manually modifying the database
during the demo.

------------------------------------------------------------------------

# 13. Development Phases

Follow these phases in order.

## Phase 0 --- Project Reconnaissance

Before implementation: - Inspect the existing repository. - Inspect
existing code, dependencies and configuration. - Identify existing
conventions. - Identify available AWS credentials and deployment
configuration. - Produce a concise architecture and implementation
plan. - Do not overwrite working code without inspection.

## Phase 1 --- Backend Foundation

-   Set up Python project using uv.
-   Configure FastAPI.
-   Configure PostgreSQL connection via environment-driven `DATABASE_URL` (Supabase for development).
-   Create SQLAlchemy models.
-   Configure Alembic.
-   Implement health endpoint.
-   Implement database connection and migrations.

**Exit criterion:** Backend starts and database migrations succeed.

## Phase 2 --- Core Domain Logic

-   Implement commitment service.
-   Implement availability service.
-   Implement proposal service.
-   Implement deterministic feasibility engine.
-   Implement event history service.
-   Implement transactional approval logic.
-   Write unit tests.

**Exit criterion:** All core domain tests pass.

## Phase 3 --- MCP Integration

-   Set up official MCP Python SDK v2.
-   Implement domain-specific tools.
-   Connect tools to application services.
-   Configure Streamable HTTP.
-   Test with MCP Inspector.
-   Verify structured outputs.

**Exit criterion:** A compatible MCP client can create, retrieve and
reschedule commitments.

## Phase 4 --- Frontend

-   Build dashboard.
-   Build commitment management.
-   Build availability management.
-   Build proposal review interface.
-   Build history timeline.
-   Connect frontend to FastAPI.

**Exit criterion:** Complete demo workflow can be performed through the
dashboard and AI client.

## Phase 5 --- Integration and Deployment

-   Run backend and frontend integration tests.
-   Verify persistence across restarts.
-   Test concurrent and stale updates.
-   Deploy backend and database to AWS if credentials and budget permit.
-   Deploy frontend.
-   Configure HTTPS and MCP endpoint.
-   Verify external MCP connectivity.

**Exit criterion:** Hosted demo works end to end.

------------------------------------------------------------------------

# 14. Non-Functional Requirements

-   Maintain a modular monolith architecture.
-   Keep business logic independent of FastAPI and MCP handlers.
-   Use typed Python functions and Pydantic schemas.
-   Use UTC internally.
-   Use database transactions for state-changing operations.
-   Maintain consistent commitment history.
-   Avoid duplicated business logic.
-   Keep AI provider independent.
-   Return predictable structured errors.
-   Make local development possible without AWS.
-   Maintain a clear README with setup instructions.
-   Include `.env.example`.
-   Include automated tests.
-   Do not commit credentials or real student data.

------------------------------------------------------------------------

# 15. Explicit Out-of-Scope Features

Do NOT implement these in the initial MVP: - Website blocking. - Mobile
application. - Browser extension. - Google Calendar integration. -
WhatsApp or Telegram integration. - ElevenLabs voice reminders. -
AI-generated quizzes. - Flashcards. - Full academic material hub. -
Vector database or RAG pipeline. - Financial penalties. - Punishment
mechanisms. - Buddy accountability system. - Multiple AI model
integrations. - Complex machine-learning predictions. - Autonomous
background agents. - Multi-agent orchestration.

These may be considered after the core MVP works.

------------------------------------------------------------------------

# 16. Acceptance Criteria

The MVP is complete only when:

-   [ ] Backend starts successfully.
-   [ ] PostgreSQL database and migrations work.
-   [ ] A user can create and retrieve commitments.
-   [ ] Availability can be configured.
-   [ ] Reschedule proposals can be created.
-   [ ] The feasibility engine detects scheduling conflicts.
-   [ ] The feasibility engine calculates workload capacity.
-   [ ] Missing information produces an `INSUFFICIENT_DATA` result.
-   [ ] An infeasible proposal cannot be silently applied.
-   [ ] A feasible proposal can be explicitly approved.
-   [ ] Rejected proposals leave the original commitment unchanged.
-   [ ] Approved proposals update the current commitment.
-   [ ] Every change creates an event history record.
-   [ ] Stale proposals cannot overwrite newer commitment versions.
-   [ ] MCP tools work through MCP Inspector.
-   [ ] At least one compatible AI host can call the MCP tools.
-   [ ] The React dashboard displays commitments and history.
-   [ ] The complete demo scenario works end to end.
-   [ ] No secrets are exposed in the repository.

------------------------------------------------------------------------

# 17. Project Execution Rules for GSD

1.  Read the entire specification before implementation.
2.  Inspect the existing repository before changing files.
3.  Do not assume the repository is empty.
4.  Preserve existing working implementations where possible.
5.  Follow the project's established GSD workflow and conventions.
6.  Break implementation into verifiable phases.
7.  Do not implement future features simply because they seem useful.
8.  Do not introduce additional frameworks without a concrete
    requirement.
9.  Do not replace deterministic feasibility rules with LLM reasoning.
10. Do not claim a feature is complete without testing it.
11. Keep the README and project documentation updated.
12. Run tests after every major implementation phase.
13. If a requirement is ambiguous, document the ambiguity and propose
    the smallest safe interpretation instead of silently inventing
    behaviour.
14. Prioritise a working end-to-end MCP workflow over visual polish.

## Final Product Principle

> **The AI proposes. The MCP server validates. The student authorises.
> The database remembers.**

The MVP succeeds when a student can ask an AI assistant to reschedule a
missed study commitment, receive a genuine feasibility check from the
MCP server, approve a realistic alternative and retrieve the complete
commitment history afterwards.
