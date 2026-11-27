"""Commitment management application service."""

import uuid
from datetime import datetime, time, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.core.time_utils import ensure_utc
from app.models.enums import CommitmentStatus, EventActor, EventType
from app.models.models import Commitment
from app.schemas.domain import (
    CommitmentCreate,
    CommitmentFilter,
    CommitmentOutcomeInput,
    CommitmentUpdate,
)
from app.services.history_service import append_event


def create_commitment(
    db: Session,
    *,
    user_id: uuid.UUID,
    data: CommitmentCreate,
    actor: EventActor = EventActor.USER,
) -> Commitment:
    """Create a new commitment and append COMMITMENT_CREATED in one transaction."""
    start_utc = ensure_utc(data.scheduled_start)
    end_utc = ensure_utc(data.scheduled_end)
    deadline_utc = ensure_utc(data.deadline)

    if end_utc <= start_utc:
        raise ValidationError("scheduled_end must be after scheduled_start.")
    if data.estimated_minutes <= 0:
        raise ValidationError("estimated_minutes must be positive.")

    commitment = Commitment(
        user_id=user_id,
        title=data.title,
        subject=data.subject,
        description=data.description,
        scheduled_start=start_utc,
        scheduled_end=end_utc,
        deadline=deadline_utc,
        estimated_minutes=data.estimated_minutes,
        priority=data.priority,
        status=CommitmentStatus.PLANNED,
        version=1,
    )
    db.add(commitment)
    db.flush()

    append_event(
        db,
        commitment_id=commitment.id,
        user_id=user_id,
        event_type=EventType.COMMITMENT_CREATED,
        actor=actor,
        event_data={
            "title": commitment.title,
            "subject": commitment.subject,
            "scheduled_start": start_utc.isoformat(),
            "scheduled_end": end_utc.isoformat(),
            "deadline": deadline_utc.isoformat(),
            "estimated_minutes": commitment.estimated_minutes,
            "version": commitment.version,
        },
    )
    db.commit()
    db.refresh(commitment)
    return commitment


def get_commitments(
    db: Session,
    *,
    user_id: uuid.UUID,
    filters: CommitmentFilter | None = None,
) -> list[Commitment]:
    """List commitments scoped to user_id with optional filters."""
    stmt = select(Commitment).where(Commitment.user_id == user_id)

    if filters is not None:
        if filters.start_date is not None:
            start_dt = datetime.combine(filters.start_date, time.min, tzinfo=timezone.utc)
            stmt = stmt.where(Commitment.scheduled_end >= start_dt)
        if filters.end_date is not None:
            end_dt = datetime.combine(filters.end_date, time.max, tzinfo=timezone.utc)
            stmt = stmt.where(Commitment.scheduled_start <= end_dt)
        if filters.subject is not None:
            stmt = stmt.where(Commitment.subject == filters.subject)
        if filters.status is not None:
            stmt = stmt.where(Commitment.status == filters.status)

    stmt = stmt.order_by(Commitment.scheduled_start.asc())
    return list(db.scalars(stmt).all())


def get_commitment(
    db: Session,
    *,
    user_id: uuid.UUID,
    commitment_id: uuid.UUID,
) -> Commitment:
    """Retrieve a single commitment scoped to user_id."""
    commitment = db.scalar(
        select(Commitment).where(Commitment.id == commitment_id, Commitment.user_id == user_id)
    )
    if commitment is None:
        raise NotFoundError("Commitment not found.")
    return commitment


def update_commitment(
    db: Session,
    *,
    user_id: uuid.UUID,
    commitment_id: uuid.UUID,
    data: CommitmentUpdate,
    actor: EventActor = EventActor.USER,
) -> Commitment:
    """Update editable fields on a commitment, increment version, and log COMMITMENT_UPDATED."""
    commitment = get_commitment(db, user_id=user_id, commitment_id=commitment_id)
    changes: dict[str, object] = {}

    if data.title is not None:
        commitment.title = data.title
        changes["title"] = data.title
    if data.subject is not None:
        commitment.subject = data.subject
        changes["subject"] = data.subject
    if data.description is not None:
        commitment.description = data.description
        changes["description"] = data.description
    if data.scheduled_start is not None or data.scheduled_end is not None:
        raise ConflictError(
            "Scheduled time changes must go through the Commitment Integrity Gate (propose_reschedule).",
            code="SCHEDULE_CHANGE_REQUIRES_INTEGRITY_GATE",
        )
    if data.estimated_minutes is not None:
        if data.estimated_minutes <= 0:
            raise ValidationError("estimated_minutes must be positive.")
        commitment.estimated_minutes = data.estimated_minutes
        changes["estimated_minutes"] = data.estimated_minutes
    if data.deadline is not None:
        commitment.deadline = ensure_utc(data.deadline)
        changes["deadline"] = commitment.deadline.isoformat()
    if data.priority is not None:
        commitment.priority = data.priority
        changes["priority"] = data.priority.value

    if not changes:
        return commitment

    commitment.version += 1
    changes["version"] = commitment.version
    append_event(
        db,
        commitment_id=commitment.id,
        user_id=user_id,
        event_type=EventType.COMMITMENT_UPDATED,
        actor=actor,
        event_data=changes,
    )
    db.commit()
    db.refresh(commitment)
    return commitment


def record_outcome(
    db: Session,
    *,
    user_id: uuid.UUID,
    commitment_id: uuid.UUID,
    data: CommitmentOutcomeInput,
    actor: EventActor = EventActor.USER,
) -> tuple[Commitment, uuid.UUID]:
    """Record progress or outcome (IN_PROGRESS, COMPLETED, MISSED) with history."""
    commitment = get_commitment(db, user_id=user_id, commitment_id=commitment_id)

    previous_status = commitment.status
    commitment.status = data.outcome
    if data.actual_minutes is not None:
        commitment.actual_minutes = data.actual_minutes
    commitment.version += 1

    if data.outcome == CommitmentStatus.COMPLETED:
        event_type = EventType.COMMITMENT_COMPLETED
    elif data.outcome == CommitmentStatus.MISSED:
        event_type = EventType.COMMITMENT_MISSED
    elif previous_status == CommitmentStatus.PLANNED:
        event_type = EventType.SESSION_STARTED
    else:
        event_type = EventType.PROGRESS_RECORDED

    event = append_event(
        db,
        commitment_id=commitment.id,
        user_id=user_id,
        event_type=event_type,
        actor=actor,
        event_data={
            "previous_status": previous_status.value,
            "new_status": commitment.status.value,
            "actual_minutes": commitment.actual_minutes,
            "notes": data.notes,
            "version": commitment.version,
        },
    )
    db.commit()
    db.refresh(commitment)
    return commitment, event.id


def start_commitment(
    db: Session,
    *,
    user_id: uuid.UUID,
    commitment_id: uuid.UUID,
    actor: EventActor = EventActor.USER,
) -> Commitment:
    """Transition PLANNED -> IN_PROGRESS idempotently."""
    commitment = get_commitment(db, user_id=user_id, commitment_id=commitment_id)
    if commitment.status == CommitmentStatus.IN_PROGRESS:
        return commitment
    if commitment.status != CommitmentStatus.PLANNED:
        raise ConflictError(
            f"Cannot start commitment in status {commitment.status.value}.",
            code="INVALID_STATUS_TRANSITION",
        )
    updated, _ = record_outcome(
        db,
        user_id=user_id,
        commitment_id=commitment_id,
        data=CommitmentOutcomeInput(outcome=CommitmentStatus.IN_PROGRESS),
        actor=actor,
    )
    return updated


def complete_commitment(
    db: Session,
    *,
    user_id: uuid.UUID,
    commitment_id: uuid.UUID,
    actual_minutes: int | None = None,
    note: str | None = None,
    actor: EventActor = EventActor.USER,
) -> Commitment:
    """Transition PLANNED or IN_PROGRESS -> COMPLETED idempotently."""
    commitment = get_commitment(db, user_id=user_id, commitment_id=commitment_id)
    if commitment.status == CommitmentStatus.COMPLETED:
        return commitment
    if commitment.status not in (CommitmentStatus.PLANNED, CommitmentStatus.IN_PROGRESS):
        raise ConflictError(
            f"Cannot complete commitment in status {commitment.status.value}.",
            code="INVALID_STATUS_TRANSITION",
        )
    updated, _ = record_outcome(
        db,
        user_id=user_id,
        commitment_id=commitment_id,
        data=CommitmentOutcomeInput(
            outcome=CommitmentStatus.COMPLETED,
            actual_minutes=actual_minutes,
            notes=note,
        ),
        actor=actor,
    )
    return updated


def cancel_commitment(
    db: Session,
    *,
    user_id: uuid.UUID,
    commitment_id: uuid.UUID,
    reason: str,
    actor: EventActor = EventActor.USER,
) -> Commitment:
    """Cancel a commitment with a reason and append COMMITMENT_CANCELLED idempotently."""
    commitment = get_commitment(db, user_id=user_id, commitment_id=commitment_id)
    if commitment.status == CommitmentStatus.CANCELLED:
        return commitment
    if commitment.status == CommitmentStatus.COMPLETED:
        raise ConflictError(
            "Cannot cancel a completed commitment.",
            code="INVALID_STATUS_TRANSITION",
        )

    previous_status = commitment.status
    commitment.status = CommitmentStatus.CANCELLED
    commitment.version += 1

    append_event(
        db,
        commitment_id=commitment.id,
        user_id=user_id,
        event_type=EventType.COMMITMENT_CANCELLED,
        actor=actor,
        event_data={
            "previous_status": previous_status.value,
            "new_status": CommitmentStatus.CANCELLED.value,
            "reason": reason,
            "version": commitment.version,
        },
    )
    db.commit()
    db.refresh(commitment)
    return commitment
