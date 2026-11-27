"""Official MCP Python SDK v2 server exposing Procrastination Bouncer tools."""

import uuid
from datetime import date as dt_date, datetime, time as dt_time
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from app.core.exceptions import DomainError
from app.db.seed import ensure_demo_user
from app.db.session import SessionLocal
from app.models.enums import (
    ApprovalStatus,
    CommitmentPriority,
    CommitmentStatus,
    EventActor,
    FeasibilityStatus,
)
from app.schemas.domain import (
    AvailabilityCreate,
    AvailabilityRead,
    CommitmentCreate,
    CommitmentEventRead,
    CommitmentFilter,
    CommitmentOutcomeInput,
    CommitmentRead,
    CommitmentUpdate,
    DailyStatusOutput,
    FeasibilityResult,
    ProposalCreate,
    ProposalRead,
)
from app.services import (
    availability_service,
    commitment_service,
    daily_status_service,
    history_service,
    proposal_service,
)


class CreateCommitmentOutput(BaseModel):
    commitment_id: uuid.UUID
    status: CommitmentStatus
    created_at: datetime


class CommitmentListOutput(BaseModel):
    commitments: list[CommitmentRead]


class AvailabilityListOutput(BaseModel):
    intervals: list[AvailabilityRead]


class ProposeRescheduleOutput(BaseModel):
    proposal_id: uuid.UUID
    feasibility_status: FeasibilityStatus
    approval_status: ApprovalStatus
    is_feasible: bool
    conflicts: list[dict[str, Any]]
    warnings: list[dict[str, Any]]
    remaining_workload_minutes: int
    available_capacity_minutes: int
    workload_slack_minutes: int
    explanation: str


class RecordOutcomeOutput(BaseModel):
    commitment_id: uuid.UUID
    status: CommitmentStatus
    version: int
    event_id: uuid.UUID


class CommitmentHistoryOutput(BaseModel):
    events: list[CommitmentEventRead]


mcp = MCPServer(
    name="procrastination-bouncer",
    title="Procrastination Bouncer",
    description=(
        "Academic commitment management with a deterministic Commitment Integrity Gate. "
        "AI clients may inspect schedules, check feasibility, and propose reschedules, "
        "but cannot silently overwrite commitments."
    ),
    version="0.1.0",
)


def _parse_uuid(raw_id: str, label: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw_id)
    except ValueError as exc:
        raise ToolError(f"Invalid {label} UUID: '{raw_id}'.") from exc


@mcp.tool(
    description=(
        "Create a new academic study commitment. "
        "Datetimes must be ISO-8601 strings (e.g. '2026-11-30T18:00:00Z')."
    ),
    structured_output=True,
)
def create_commitment(
    title: str,
    subject: str,
    scheduled_start: datetime,
    scheduled_end: datetime,
    estimated_minutes: int,
    deadline: datetime,
    priority: CommitmentPriority = CommitmentPriority.MEDIUM,
    description: str | None = None,
) -> CreateCommitmentOutput:
    """Create a commitment for the active student."""
    try:
        payload = CommitmentCreate(
            title=title,
            subject=subject,
            description=description,
            scheduled_start=scheduled_start,
            scheduled_end=scheduled_end,
            estimated_minutes=estimated_minutes,
            deadline=deadline,
            priority=priority,
        )
        with SessionLocal() as db:
            user = ensure_demo_user(db)
            created = commitment_service.create_commitment(
                db, user_id=user.id, data=payload, actor=EventActor.AI_CLIENT
            )
            return CreateCommitmentOutput(
                commitment_id=created.id,
                status=created.status,
                created_at=created.created_at,
            )
    except DomainError as exc:
        raise ToolError(f"{exc.code}: {exc.message}") from exc


@mcp.tool(
    description="Retrieve commitments for the active student, optionally filtered by date range, subject, or status.",
    structured_output=True,
)
def get_commitments(
    start_date: dt_date | None = None,
    end_date: dt_date | None = None,
    subject: str | None = None,
    status: CommitmentStatus | None = None,
) -> CommitmentListOutput:
    """List commitments matching optional filters."""
    with SessionLocal() as db:
        user = ensure_demo_user(db)
        filters = CommitmentFilter(
            start_date=start_date,
            end_date=end_date,
            subject=subject,
            status=status,
        )
        items = commitment_service.get_commitments(db, user_id=user.id, filters=filters)
        return CommitmentListOutput(
            commitments=[CommitmentRead.model_validate(item) for item in items]
        )


@mcp.tool(
    description="Retrieve full details and current optimistic-concurrency version of a single commitment.",
    structured_output=True,
)
def get_commitment(commitment_id: str) -> CommitmentRead:
    """Retrieve a single commitment by UUID."""
    cid = _parse_uuid(commitment_id, "commitment_id")
    try:
        with SessionLocal() as db:
            user = ensure_demo_user(db)
            item = commitment_service.get_commitment(db, user_id=user.id, commitment_id=cid)
            return CommitmentRead.model_validate(item)
    except DomainError as exc:
        raise ToolError(f"{exc.code}: {exc.message}") from exc


@mcp.tool(
    description="Retrieve the student's declared study availability intervals between start_date and end_date (YYYY-MM-DD).",
    structured_output=True,
)
def get_availability(start_date: dt_date, end_date: dt_date) -> AvailabilityListOutput:
    """Retrieve availability intervals in the given date range."""
    with SessionLocal() as db:
        user = ensure_demo_user(db)
        slots = availability_service.get_availability(
            db, user_id=user.id, start_date=start_date, end_date=end_date
        )
        return AvailabilityListOutput(
            intervals=[AvailabilityRead.model_validate(slot) for slot in slots]
        )


@mcp.tool(
    description=(
        "Add a manual study availability interval for a date (YYYY-MM-DD) and local start_time/end_time (HH:MM:SS)."
    ),
    structured_output=True,
)
def set_availability(date: dt_date, start_time: dt_time, end_time: dt_time) -> AvailabilityRead:
    """Create a manual availability window in the user's configured timezone (stored as UTC)."""
    try:
        payload = AvailabilityCreate(date=date, start_time=start_time, end_time=end_time)
        with SessionLocal() as db:
            user = ensure_demo_user(db)
            slot = availability_service.set_availability(db, user_id=user.id, data=payload)
            return AvailabilityRead.model_validate(slot)
    except DomainError as exc:
        raise ToolError(f"{exc.code}: {exc.message}") from exc


@mcp.tool(
    description=(
        "Propose a reschedule for a commitment and run the deterministic feasibility engine. "
        "Does NOT modify the original commitment; creates a PENDING proposal for student approval."
    ),
    structured_output=True,
)
def propose_reschedule(
    commitment_id: str,
    proposed_start: datetime,
    proposed_end: datetime,
    reason: str = Field(min_length=1),
) -> ProposeRescheduleOutput:
    """Create and evaluate a reschedule proposal without modifying the commitment."""
    cid = _parse_uuid(commitment_id, "commitment_id")
    try:
        payload = ProposalCreate(
            commitment_id=cid,
            proposed_start=proposed_start,
            proposed_end=proposed_end,
            reason=reason,
        )
        with SessionLocal() as db:
            user = ensure_demo_user(db)
            proposal = proposal_service.propose_reschedule(
                db, user_id=user.id, data=payload, actor=EventActor.AI_CLIENT
            )
            ev = proposal.evaluation_result
            return ProposeRescheduleOutput(
                proposal_id=proposal.id,
                feasibility_status=proposal.feasibility_status,
                approval_status=proposal.approval_status,
                is_feasible=bool(ev.get("is_feasible", False)),
                conflicts=list(ev.get("conflicts", [])),
                warnings=list(ev.get("warnings", [])),
                remaining_workload_minutes=int(ev.get("remaining_workload_minutes", 0)),
                available_capacity_minutes=int(ev.get("available_capacity_minutes", 0)),
                workload_slack_minutes=int(ev.get("workload_slack_minutes", 0)),
                explanation=str(ev.get("explanation", "")),
            )
    except DomainError as exc:
        raise ToolError(f"{exc.code}: {exc.message}") from exc


@mcp.tool(
    description=(
        "Dry-run deterministic schedule feasibility check for a proposed time window. "
        "Must not modify database state."
    ),
    structured_output=True,
)
def check_schedule_feasibility(
    commitment_id: str,
    proposed_start: datetime,
    proposed_end: datetime,
) -> FeasibilityResult:
    """Evaluate schedule feasibility without creating a proposal or mutating state."""
    cid = _parse_uuid(commitment_id, "commitment_id")
    try:
        with SessionLocal() as db:
            user = ensure_demo_user(db)
            return proposal_service.check_schedule_feasibility(
                db,
                user_id=user.id,
                commitment_id=cid,
                proposed_start=proposed_start,
                proposed_end=proposed_end,
            )
    except DomainError as exc:
        raise ToolError(f"{exc.code}: {exc.message}") from exc


@mcp.tool(
    description="Retrieve a reschedule proposal and its feasibility evaluation by proposal_id.",
    structured_output=True,
)
def get_proposal(proposal_id: str) -> ProposalRead:
    """Retrieve a reschedule proposal."""
    pid = _parse_uuid(proposal_id, "proposal_id")
    try:
        with SessionLocal() as db:
            user = ensure_demo_user(db)
            proposal = proposal_service.get_proposal(db, user_id=user.id, proposal_id=pid)
            return ProposalRead.model_validate(proposal)
    except DomainError as exc:
        raise ToolError(f"{exc.code}: {exc.message}") from exc


@mcp.tool(
    description="Record commitment progress or outcome (IN_PROGRESS, COMPLETED, or MISSED) with optional actual_minutes and notes.",
    structured_output=True,
)
def record_outcome(
    commitment_id: str,
    outcome: CommitmentStatus,
    actual_minutes: int | None = None,
    notes: str | None = None,
) -> RecordOutcomeOutput:
    """Record an outcome on a commitment and append an audit event."""
    cid = _parse_uuid(commitment_id, "commitment_id")
    try:
        payload = CommitmentOutcomeInput(
            outcome=outcome,
            actual_minutes=actual_minutes,
            notes=notes,
        )
        with SessionLocal() as db:
            user = ensure_demo_user(db)
            updated, event_id = commitment_service.record_outcome(
                db,
                user_id=user.id,
                commitment_id=cid,
                data=payload,
                actor=EventActor.AI_CLIENT,
            )
            return RecordOutcomeOutput(
                commitment_id=updated.id,
                status=updated.status,
                version=updated.version,
                event_id=event_id,
            )
    except DomainError as exc:
        raise ToolError(f"{exc.code}: {exc.message}") from exc


@mcp.tool(
    description="Retrieve the chronologically ordered append-only event history for a commitment.",
    structured_output=True,
)
def get_commitment_history(commitment_id: str) -> CommitmentHistoryOutput:
    """Return chronological event records for a commitment."""
    cid = _parse_uuid(commitment_id, "commitment_id")
    try:
        with SessionLocal() as db:
            user = ensure_demo_user(db)
            events = history_service.get_commitment_history(
                db, user_id=user.id, commitment_id=cid
            )
            return CommitmentHistoryOutput(
                events=[CommitmentEventRead.model_validate(ev) for ev in events]
            )
    except DomainError as exc:
        raise ToolError(f"{exc.code}: {exc.message}") from exc


@mcp.tool(
    description="Start a PLANNED study commitment (transitions PLANNED -> IN_PROGRESS idempotently).",
    structured_output=True,
)
def start_commitment(commitment_id: str) -> CommitmentRead:
    """Start a planned commitment."""
    cid = _parse_uuid(commitment_id, "commitment_id")
    try:
        with SessionLocal() as db:
            user = ensure_demo_user(db)
            updated = commitment_service.start_commitment(
                db, user_id=user.id, commitment_id=cid, actor=EventActor.AI_CLIENT
            )
            return CommitmentRead.model_validate(updated)
    except DomainError as exc:
        raise ToolError(f"{exc.code}: {exc.message}") from exc


@mcp.tool(
    description=(
        "Complete an IN_PROGRESS or PLANNED study commitment, optionally recording actual_minutes and a note."
    ),
    structured_output=True,
)
def complete_commitment(
    commitment_id: str,
    actual_minutes: int | None = None,
    note: str | None = None,
) -> CommitmentRead:
    """Complete a commitment."""
    cid = _parse_uuid(commitment_id, "commitment_id")
    try:
        with SessionLocal() as db:
            user = ensure_demo_user(db)
            updated = commitment_service.complete_commitment(
                db,
                user_id=user.id,
                commitment_id=cid,
                actual_minutes=actual_minutes,
                note=note,
                actor=EventActor.AI_CLIENT,
            )
            return CommitmentRead.model_validate(updated)
    except DomainError as exc:
        raise ToolError(f"{exc.code}: {exc.message}") from exc


@mcp.tool(
    description="Cancel a commitment with a reason and record a COMMITMENT_CANCELLED history event.",
    structured_output=True,
)
def cancel_commitment(
    commitment_id: str,
    reason: str = Field(min_length=1),
) -> CommitmentRead:
    """Cancel a commitment."""
    cid = _parse_uuid(commitment_id, "commitment_id")
    try:
        with SessionLocal() as db:
            user = ensure_demo_user(db)
            updated = commitment_service.cancel_commitment(
                db,
                user_id=user.id,
                commitment_id=cid,
                reason=reason,
                actor=EventActor.AI_CLIENT,
            )
            return CommitmentRead.model_validate(updated)
    except DomainError as exc:
        raise ToolError(f"{exc.code}: {exc.message}") from exc


@mcp.tool(
    description=(
        "Edit commitment details (title, subject, description, priority, estimated_minutes, deadline). "
        "Does NOT change scheduled_start or scheduled_end; use propose_reschedule for schedule changes."
    ),
    structured_output=True,
)
def update_commitment(
    commitment_id: str,
    title: str | None = None,
    subject: str | None = None,
    description: str | None = None,
    priority: CommitmentPriority | None = None,
    estimated_minutes: int | None = None,
    deadline: datetime | None = None,
) -> CommitmentRead:
    """Edit non-schedule fields on a commitment."""
    cid = _parse_uuid(commitment_id, "commitment_id")
    try:
        payload = CommitmentUpdate(
            title=title,
            subject=subject,
            description=description,
            priority=priority,
            estimated_minutes=estimated_minutes,
            deadline=deadline,
        )
        with SessionLocal() as db:
            user = ensure_demo_user(db)
            updated = commitment_service.update_commitment(
                db,
                user_id=user.id,
                commitment_id=cid,
                data=payload,
                actor=EventActor.AI_CLIENT,
            )
            return CommitmentRead.model_validate(updated)
    except DomainError as exc:
        raise ToolError(f"{exc.code}: {exc.message}") from exc


@mcp.tool(
    description=(
        "Get the student's daily status check-in (today's scheduled commitments, tasks due today, "
        "overdue unfinished tasks, status counts, and workload summary). "
        "Use this tool whenever the user asks for a general daily status, today's plan, or check-in."
    ),
    structured_output=True,
)
def get_daily_status() -> DailyStatusOutput:
    """Return timezone-aware daily status and first-check-of-day reminder."""
    try:
        with SessionLocal() as db:
            user = ensure_demo_user(db)
            return daily_status_service.get_daily_status(db, user_id=user.id)
    except DomainError as exc:
        raise ToolError(f"{exc.code}: {exc.message}") from exc


if __name__ == "__main__":
    mcp.run(transport="stdio")
