"""REST API endpoints for the Procrastination Bouncer dashboard."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.enums import ApprovalStatus, CommitmentStatus, EventActor
from app.models.models import User
from app.schemas.domain import (
    AvailabilityCreate,
    AvailabilityRead,
    CommitmentCancelInput,
    CommitmentCompleteInput,
    CommitmentCreate,
    CommitmentEventRead,
    CommitmentFilter,
    CommitmentOutcomeInput,
    CommitmentRead,
    CommitmentUpdate,
    DailyStatusOutput,
    ProposalApproveInput,
    ProposalCreate,
    ProposalRead,
    ProposalRejectInput,
)
from app.services import (
    availability_service,
    commitment_service,
    daily_status_service,
    history_service,
    proposal_service,
)

router = APIRouter(prefix="/api", tags=["api"])


@router.get("/commitments", response_model=list[CommitmentRead])
def list_commitments(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    subject: str | None = Query(default=None),
    status_filter: CommitmentStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[CommitmentRead]:
    """List commitments scoped to the authenticated user."""
    filters = CommitmentFilter(
        start_date=start_date,
        end_date=end_date,
        subject=subject,
        status=status_filter,
    )
    items = commitment_service.get_commitments(db, user_id=current_user.id, filters=filters)
    return [CommitmentRead.model_validate(item) for item in items]


@router.post("/commitments", response_model=CommitmentRead, status_code=status.HTTP_201_CREATED)
def create_commitment(
    payload: CommitmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CommitmentRead:
    """Create a new academic commitment."""
    created = commitment_service.create_commitment(
        db, user_id=current_user.id, data=payload, actor=EventActor.USER
    )
    return CommitmentRead.model_validate(created)


@router.get("/commitments/{commitment_id}", response_model=CommitmentRead)
def get_commitment(
    commitment_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CommitmentRead:
    """Retrieve a single commitment by ID."""
    item = commitment_service.get_commitment(
        db, user_id=current_user.id, commitment_id=commitment_id
    )
    return CommitmentRead.model_validate(item)


@router.patch("/commitments/{commitment_id}", response_model=CommitmentRead)
def update_commitment(
    commitment_id: uuid.UUID,
    payload: CommitmentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CommitmentRead:
    """Update editable commitment details and record COMMITMENT_UPDATED."""
    updated = commitment_service.update_commitment(
        db,
        user_id=current_user.id,
        commitment_id=commitment_id,
        data=payload,
        actor=EventActor.USER,
    )
    return CommitmentRead.model_validate(updated)


@router.get("/commitments/{commitment_id}/history", response_model=list[CommitmentEventRead])
def get_commitment_history(
    commitment_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[CommitmentEventRead]:
    """Retrieve chronological append-only event history for a commitment."""
    events = history_service.get_commitment_history(
        db, user_id=current_user.id, commitment_id=commitment_id
    )
    return [CommitmentEventRead.model_validate(ev) for ev in events]


@router.post("/commitments/{commitment_id}/outcome", response_model=CommitmentRead)
def record_commitment_outcome(
    commitment_id: uuid.UUID,
    payload: CommitmentOutcomeInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CommitmentRead:
    """Record IN_PROGRESS, COMPLETED, or MISSED outcome for a commitment."""
    updated, _ = commitment_service.record_outcome(
        db,
        user_id=current_user.id,
        commitment_id=commitment_id,
        data=payload,
        actor=EventActor.USER,
    )
    return CommitmentRead.model_validate(updated)


@router.post("/commitments/{commitment_id}/start", response_model=CommitmentRead)
def start_commitment(
    commitment_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CommitmentRead:
    """Start a PLANNED commitment (PLANNED -> IN_PROGRESS, idempotent)."""
    updated = commitment_service.start_commitment(
        db, user_id=current_user.id, commitment_id=commitment_id, actor=EventActor.USER
    )
    return CommitmentRead.model_validate(updated)


@router.post("/commitments/{commitment_id}/complete", response_model=CommitmentRead)
def complete_commitment(
    commitment_id: uuid.UUID,
    payload: CommitmentCompleteInput | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CommitmentRead:
    """Complete a PLANNED or IN_PROGRESS commitment with optional actual_minutes and note."""
    actual = payload.actual_minutes if payload is not None else None
    note = payload.note if payload is not None else None
    updated = commitment_service.complete_commitment(
        db,
        user_id=current_user.id,
        commitment_id=commitment_id,
        actual_minutes=actual,
        note=note,
        actor=EventActor.USER,
    )
    return CommitmentRead.model_validate(updated)


@router.post("/commitments/{commitment_id}/cancel", response_model=CommitmentRead)
def cancel_commitment(
    commitment_id: uuid.UUID,
    payload: CommitmentCancelInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CommitmentRead:
    """Cancel a commitment with a reason and record COMMITMENT_CANCELLED."""
    updated = commitment_service.cancel_commitment(
        db,
        user_id=current_user.id,
        commitment_id=commitment_id,
        reason=payload.reason,
        actor=EventActor.USER,
    )
    return CommitmentRead.model_validate(updated)


@router.get("/daily-status", response_model=DailyStatusOutput)
def get_daily_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DailyStatusOutput:
    """Return today's commitments, due today, overdue tasks, and first-check status."""
    return daily_status_service.get_daily_status(db, user_id=current_user.id)


@router.get("/availability", response_model=list[AvailabilityRead])
def get_availability(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[AvailabilityRead]:
    """Retrieve student availability intervals."""
    slots = availability_service.get_availability(
        db, user_id=current_user.id, start_date=start_date, end_date=end_date
    )
    return [AvailabilityRead.model_validate(slot) for slot in slots]


@router.post("/availability", response_model=AvailabilityRead, status_code=status.HTTP_201_CREATED)
def create_availability(
    payload: AvailabilityCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AvailabilityRead:
    """Create a manual study availability interval."""
    slot = availability_service.set_availability(db, user_id=current_user.id, data=payload)
    return AvailabilityRead.model_validate(slot)


@router.get("/proposals", response_model=list[ProposalRead])
def list_proposals(
    approval_status: ApprovalStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ProposalRead]:
    """List reschedule proposals for the active user."""
    items = proposal_service.list_proposals(
        db, user_id=current_user.id, approval_status=approval_status
    )
    return [ProposalRead.model_validate(item) for item in items]


@router.post("/proposals", response_model=ProposalRead, status_code=status.HTTP_201_CREATED)
def create_proposal(
    payload: ProposalCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProposalRead:
    """Create and evaluate a reschedule proposal without modifying the commitment."""
    proposal = proposal_service.propose_reschedule(
        db, user_id=current_user.id, data=payload, actor=EventActor.USER
    )
    return ProposalRead.model_validate(proposal)


@router.get("/proposals/{proposal_id}", response_model=ProposalRead)
def get_proposal(
    proposal_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProposalRead:
    """Retrieve a reschedule proposal and its feasibility evaluation."""
    proposal = proposal_service.get_proposal(
        db, user_id=current_user.id, proposal_id=proposal_id
    )
    return ProposalRead.model_validate(proposal)


@router.post("/proposals/{proposal_id}/approve", response_model=ProposalRead)
def approve_proposal(
    proposal_id: uuid.UUID,
    payload: ProposalApproveInput | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProposalRead:
    """Explicitly approve a feasible reschedule proposal."""
    ack = payload.acknowledge_warnings if payload is not None else False
    approved, _ = proposal_service.approve_proposal(
        db,
        user_id=current_user.id,
        proposal_id=proposal_id,
        acknowledge_warnings=ack,
    )
    return ProposalRead.model_validate(approved)


@router.post("/proposals/{proposal_id}/reject", response_model=ProposalRead)
def reject_proposal(
    proposal_id: uuid.UUID,
    payload: ProposalRejectInput | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProposalRead:
    """Explicitly reject a reschedule proposal without modifying the commitment."""
    reason = payload.reason if payload is not None else None
    rejected = proposal_service.reject_proposal(
        db,
        user_id=current_user.id,
        proposal_id=proposal_id,
        reason=reason,
    )
    return ProposalRead.model_validate(rejected)
