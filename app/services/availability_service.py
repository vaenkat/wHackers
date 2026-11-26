"""Student study availability application service."""

import uuid
from datetime import date, datetime, time, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationError
from app.core.time_utils import ensure_utc, local_date_time_to_utc
from app.models.models import Availability, User
from app.schemas.domain import AvailabilityCreate


def set_availability(
    db: Session,
    *,
    user_id: uuid.UUID,
    data: AvailabilityCreate,
) -> Availability:
    """Store a study availability interval in UTC."""
    user = db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise NotFoundError("User not found.")

    if data.available_start is not None and data.available_end is not None:
        start_utc = ensure_utc(data.available_start)
        end_utc = ensure_utc(data.available_end)
    else:
        assert data.date is not None and data.start_time is not None and data.end_time is not None
        start_utc = local_date_time_to_utc(data.date, data.start_time, user.timezone)
        end_utc = local_date_time_to_utc(data.date, data.end_time, user.timezone)

    if end_utc <= start_utc:
        raise ValidationError("Availability end time must be after start time.")

    slot = Availability(
        user_id=user_id,
        available_start=start_utc,
        available_end=end_utc,
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return slot


def get_availability(
    db: Session,
    *,
    user_id: uuid.UUID,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[Availability]:
    """Retrieve availability intervals scoped to user_id and optional UTC date bounds."""
    stmt = select(Availability).where(Availability.user_id == user_id)

    if start_date is not None:
        start_dt = datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        stmt = stmt.where(Availability.available_end >= start_dt)
    if end_date is not None:
        end_dt = datetime.combine(end_date, time.max, tzinfo=timezone.utc)
        stmt = stmt.where(Availability.available_start <= end_dt)

    stmt = stmt.order_by(Availability.available_start.asc())
    return list(db.scalars(stmt).all())
