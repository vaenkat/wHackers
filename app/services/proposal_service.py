"""Commitment Integrity Gate: proposal creation, evaluation, approval, and rejection."""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, StaleVersionError
from app.core.time_utils import ensure_utc, utc_now
from app.models.enums import (
    ApprovalStatus,
    CommitmentStatus,
    EventActor,
    EventType,
    FeasibilityStatus,
)
from app.models.models import Availability, Commitment, RescheduleProposal
from app.schemas.domain import FeasibilityResult, ProposalCreate
from app.services.commitment_service import get_commitment
from app.services.feasibility_engine import evaluate_feasibility
from app.services.history_service import append_event

DEFAULT_PROPOSAL_TTL_HOURS = 24


def _load_feasibility_context(
    db: Session, *, user_id: uuid.UUID, commitment_id: uuid.UUID
) -> tuple[Commitment, list[Commitment], list[Availability]]:
    target = get_commitment(db, user_id=user_id, commitment_id=commitment_id)
    all_commitments = list(
        db.scalars(select(Commitment).where(Commitment.user_id == user_id)).all()
    )
    availability_slots = list(
        db.scalars(select(Availability).where(Availability.user_id == user_id)).all()
    )
    return target, all_commitments, availability_slots


def check_schedule_feasibility(
    db: Session,
    *,
    user_id: uuid.UUID,
    commitment_id: uuid.UUID,
    proposed_start: datetime,
    proposed_end: datetime,
    now: datetime | None = None,
) -> FeasibilityResult:
    """Evaluate schedule feasibility without persisting a proposal or mutating state."""
    target, all_commitments, availability_slots = _load_feasibility_context(
        db, user_id=user_id, commitment_id=commitment_id
    )
    return evaluate_feasibility(
        target_commitment=target,
        proposed_start=proposed_start,
        proposed_end=proposed_end,
        all_commitments=all_commitments,
        availability_slots=availability_slots,
        now=now,
    )


def propose_reschedule(
    db: Session,
    *,
    user_id: uuid.UUID,
    data: ProposalCreate,
    actor: EventActor = EventActor.AI_CLIENT,
    now: datetime | None = None,
) -> RescheduleProposal:
    """Create and evaluate a reschedule proposal without modifying the commitment."""
    current_time = ensure_utc(now) if now is not None else utc_now()
    p_start = ensure_utc(data.proposed_start)
    p_end = ensure_utc(data.proposed_end)

    target, all_commitments, availability_slots = _load_feasibility_context(
        db, user_id=user_id, commitment_id=data.commitment_id
    )
    result = evaluate_feasibility(
        target_commitment=target,
        proposed_start=p_start,
        proposed_end=p_end,
        all_commitments=all_commitments,
        availability_slots=availability_slots,
        now=current_time,
    )

    proposal = RescheduleProposal(
        commitment_id=target.id,
        user_id=user_id,
        original_version=target.version,
        proposed_start=p_start,
        proposed_end=p_end,
        reason=data.reason,
        feasibility_status=result.status,
        approval_status=ApprovalStatus.PENDING,
        evaluation_result=result.model_dump(mode="json"),
        expires_at=current_time + timedelta(hours=DEFAULT_PROPOSAL_TTL_HOURS),
    )
    db.add(proposal)
    db.flush()

    event_time = utc_now()
    append_event(
        db,
        commitment_id=target.id,
        user_id=user_id,
        event_type=EventType.RESCHEDULE_PROPOSED,
        actor=actor,
        event_data={
            "proposal_id": str(proposal.id),
            "original_version": target.version,
            "proposed_start": p_start.isoformat(),
            "proposed_end": p_end.isoformat(),
            "reason": data.reason,
        },
        created_at=event_time,
    )
    append_event(
        db,
        commitment_id=target.id,
        user_id=user_id,
        event_type=EventType.RESCHEDULE_EVALUATED,
        actor=EventActor.SYSTEM,
        event_data={
            "proposal_id": str(proposal.id),
            "feasibility_status": result.status.value,
            "is_feasible": result.is_feasible,
            "conflicts": [c.model_dump(mode="json") for c in result.conflicts],
            "warnings": [w.model_dump(mode="json") for w in result.warnings],
            "workload_slack_minutes": result.workload_slack_minutes,
        },
        created_at=event_time + timedelta(microseconds=1),
    )
    db.commit()
    db.refresh(proposal)
    return proposal


def get_proposal(
    db: Session,
    *,
    user_id: uuid.UUID,
    proposal_id: uuid.UUID,
) -> RescheduleProposal:
    """Retrieve a reschedule proposal scoped to user_id."""
    proposal = db.scalar(
        select(RescheduleProposal).where(
            RescheduleProposal.id == proposal_id,
            RescheduleProposal.user_id == user_id,
        )
    )
    if proposal is None:
        raise NotFoundError("Reschedule proposal not found.")
    return proposal


def list_proposals(
    db: Session,
    *,
    user_id: uuid.UUID,
    approval_status: ApprovalStatus | None = None,
) -> list[RescheduleProposal]:
    """List reschedule proposals scoped to user_id, newest first."""
    stmt = select(RescheduleProposal).where(RescheduleProposal.user_id == user_id)
    if approval_status is not None:
        stmt = stmt.where(RescheduleProposal.approval_status == approval_status)
    stmt = stmt.order_by(RescheduleProposal.created_at.desc())
    return list(db.scalars(stmt).all())


def approve_proposal(
    db: Session,
    *,
    user_id: uuid.UUID,
    proposal_id: uuid.UUID,
    acknowledge_warnings: bool = False,
    now: datetime | None = None,
) -> tuple[RescheduleProposal, Commitment]:
    """Explicitly approve a feasible proposal and update the commitment atomically."""
    current_time = ensure_utc(now) if now is not None else utc_now()
    proposal = get_proposal(db, user_id=user_id, proposal_id=proposal_id)

    if proposal.approval_status == ApprovalStatus.REJECTED:
        raise ConflictError("Cannot approve a rejected proposal.", code="ALREADY_REJECTED")
    if proposal.approval_status == ApprovalStatus.APPROVED:
        raise ConflictError("Proposal has already been approved.", code="ALREADY_APPROVED")
    if proposal.approval_status == ApprovalStatus.EXPIRED or ensure_utc(proposal.expires_at) <= current_time:
        if proposal.approval_status == ApprovalStatus.PENDING:
            proposal.approval_status = ApprovalStatus.EXPIRED
            db.commit()
        raise ConflictError("Cannot approve an expired proposal.", code="PROPOSAL_EXPIRED")

    commitment = get_commitment(db, user_id=user_id, commitment_id=proposal.commitment_id)
    if commitment.version != proposal.original_version:
        raise StaleVersionError(
            "Commitment has changed since this proposal was evaluated."
        )

    if proposal.feasibility_status != FeasibilityStatus.FEASIBLE:
        raise ConflictError(
            f"Cannot approve proposal with feasibility status {proposal.feasibility_status.value}.",
            code="INFEASIBLE_PROPOSAL",
        )

    warnings = proposal.evaluation_result.get("warnings") or []
    if warnings and not acknowledge_warnings:
        raise ConflictError(
            "Capacity warnings exist; explicit acknowledgement is required before approval.",
            code="WARNINGS_UNACKNOWLEDGED",
        )

    previous_start = ensure_utc(commitment.scheduled_start)
    previous_end = ensure_utc(commitment.scheduled_end)
    commitment.scheduled_start = ensure_utc(proposal.proposed_start)
    commitment.scheduled_end = ensure_utc(proposal.proposed_end)
    if commitment.status == CommitmentStatus.MISSED:
        commitment.status = CommitmentStatus.PLANNED
    commitment.version += 1

    proposal.approval_status = ApprovalStatus.APPROVED

    append_event(
        db,
        commitment_id=commitment.id,
        user_id=user_id,
        event_type=EventType.RESCHEDULE_APPROVED,
        actor=EventActor.USER,
        event_data={
            "proposal_id": str(proposal.id),
            "previous_start": previous_start.isoformat(),
            "previous_end": previous_end.isoformat(),
            "new_start": commitment.scheduled_start.isoformat(),
            "new_end": commitment.scheduled_end.isoformat(),
            "acknowledge_warnings": acknowledge_warnings,
            "version": commitment.version,
        },
    )
    db.commit()
    db.refresh(proposal)
    db.refresh(commitment)
    return proposal, commitment


def reject_proposal(
    db: Session,
    *,
    user_id: uuid.UUID,
    proposal_id: uuid.UUID,
    reason: str | None = None,
) -> RescheduleProposal:
    """Explicitly reject a pending proposal without modifying the commitment."""
    proposal = get_proposal(db, user_id=user_id, proposal_id=proposal_id)

    if proposal.approval_status != ApprovalStatus.PENDING:
        raise ConflictError(
            f"Cannot reject proposal in status {proposal.approval_status.value}.",
            code="INVALID_PROPOSAL_STATE",
        )

    proposal.approval_status = ApprovalStatus.REJECTED

    append_event(
        db,
        commitment_id=proposal.commitment_id,
        user_id=user_id,
        event_type=EventType.RESCHEDULE_REJECTED,
        actor=EventActor.USER,
        event_data={
            "proposal_id": str(proposal.id),
            "reason": reason,
            "original_version": proposal.original_version,
        },
    )
    db.commit()
    db.refresh(proposal)
    return proposal
