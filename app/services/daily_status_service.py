"""Daily status check-in service with timezone awareness and atomic first-check tracking."""

import uuid
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.time_utils import ensure_utc, utc_now
from app.models.enums import CommitmentStatus
from app.models.models import Commitment, DailyStatusCheck, User
from app.schemas.domain import CommitmentRead, DailyStatusCounts, DailyStatusOutput

UNFINISHED_OVERDUE_STATUSES = {
    CommitmentStatus.PLANNED,
    CommitmentStatus.IN_PROGRESS,
    CommitmentStatus.MISSED,
}


def get_daily_status(
    db: Session,
    *,
    user_id: uuid.UUID,
    now: datetime | None = None,
) -> DailyStatusOutput:
    """Return today's schedule, due today, overdue tasks, and first-check-of-day status."""
    user = db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise NotFoundError("User not found.")

    current_utc = ensure_utc(now) if now is not None else utc_now()
    tz = ZoneInfo(user.timezone)
    local_now = current_utc.astimezone(tz)
    local_date = local_now.date()

    day_start_utc = datetime.combine(local_date, time.min, tzinfo=tz).astimezone(UTC)
    day_end_utc = datetime.combine(
        local_date + timedelta(days=1), time.min, tzinfo=tz
    ).astimezone(UTC)

    # Concurrency-safe first check detection via INSERT ... ON CONFLICT DO NOTHING RETURNING id
    stmt = (
        pg_insert(DailyStatusCheck)
        .values(
            id=uuid.uuid4(),
            user_id=user_id,
            local_date=local_date,
            timezone=user.timezone,
            first_checked_at=current_utc,
        )
        .on_conflict_do_nothing(index_elements=["user_id", "local_date"])
        .returning(DailyStatusCheck.id)
    )
    inserted_id = db.scalar(stmt)
    db.commit()
    is_first_check_today = inserted_id is not None

    all_commitments = list(
        db.scalars(
            select(Commitment)
            .where(Commitment.user_id == user_id)
            .order_by(Commitment.scheduled_start.asc())
        ).all()
    )

    scheduled_today = [
        c
        for c in all_commitments
        if ensure_utc(c.scheduled_start) < day_end_utc and ensure_utc(c.scheduled_end) > day_start_utc
    ]
    due_today = [
        c
        for c in all_commitments
        if day_start_utc <= ensure_utc(c.deadline) < day_end_utc
    ]
    overdue_unfinished = [
        c
        for c in all_commitments
        if ensure_utc(c.deadline) < day_start_utc and c.status in UNFINISHED_OVERDUE_STATUSES
    ]

    counts = DailyStatusCounts(
        planned=sum(1 for c in scheduled_today if c.status == CommitmentStatus.PLANNED),
        in_progress=sum(1 for c in scheduled_today if c.status == CommitmentStatus.IN_PROGRESS),
        completed=sum(1 for c in scheduled_today if c.status == CommitmentStatus.COMPLETED),
        missed=sum(1 for c in scheduled_today if c.status == CommitmentStatus.MISSED),
        cancelled=sum(1 for c in scheduled_today if c.status == CommitmentStatus.CANCELLED),
        due_today=len(due_today),
        overdue_unfinished=len(overdue_unfinished),
    )

    active_today_minutes = sum(
        max(0, c.estimated_minutes - (c.actual_minutes or 0))
        for c in scheduled_today
        if c.status in (CommitmentStatus.PLANNED, CommitmentStatus.IN_PROGRESS)
    )
    workload_summary = (
        f"{len(scheduled_today)} scheduled today ({active_today_minutes} remaining active min), "
        f"{len(due_today)} due today, {len(overdue_unfinished)} overdue unfinished."
    )

    reminder_message: str | None = None
    if is_first_check_today:
        reminder_message = (
            f"Daily check-in for {local_date.isoformat()} ({user.timezone}): "
            f"{counts.planned + counts.in_progress} active session(s) today, "
            f"{counts.due_today} due today, and {counts.overdue_unfinished} overdue."
        )

    return DailyStatusOutput(
        local_date=local_date,
        timezone=user.timezone,
        is_first_check_today=is_first_check_today,
        reminder_message=reminder_message,
        scheduled_today=[CommitmentRead.model_validate(c) for c in scheduled_today],
        due_today=[CommitmentRead.model_validate(c) for c in due_today],
        overdue_unfinished=[CommitmentRead.model_validate(c) for c in overdue_unfinished],
        counts=counts,
        workload_summary=workload_summary,
    )
