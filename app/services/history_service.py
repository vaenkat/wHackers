"""Append-only commitment event history service."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.time_utils import utc_now
from app.models.enums import EventActor, EventType
from app.models.models import Commitment, CommitmentEvent


def append_event(
    db: Session,
    *,
    commitment_id: uuid.UUID,
    user_id: uuid.UUID,
    event_type: EventType,
    actor: EventActor,
    event_data: dict[str, Any],
    created_at: datetime | None = None,
) -> CommitmentEvent:
    """Append an immutable event to commitment_events without committing."""
    event = CommitmentEvent(
        commitment_id=commitment_id,
        user_id=user_id,
        event_type=event_type,
        actor=actor,
        event_data=event_data,
        created_at=created_at or utc_now(),
    )
    db.add(event)
    db.flush()
    return event


def get_commitment_history(
    db: Session,
    *,
    user_id: uuid.UUID,
    commitment_id: uuid.UUID,
) -> list[CommitmentEvent]:
    """Return chronologically ordered events for a user's commitment."""
    commitment = db.scalar(
        select(Commitment).where(Commitment.id == commitment_id, Commitment.user_id == user_id)
    )
    if commitment is None:
        raise NotFoundError("Commitment not found.")

    stmt = (
        select(CommitmentEvent)
        .where(
            CommitmentEvent.commitment_id == commitment_id,
            CommitmentEvent.user_id == user_id,
        )
        .order_by(CommitmentEvent.created_at.asc(), CommitmentEvent.id.asc())
    )
    return list(db.scalars(stmt).all())
