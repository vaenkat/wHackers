"""SQLAlchemy 2.x ORM models for Procrastination Bouncer."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import (
    ApprovalStatus,
    CommitmentPriority,
    CommitmentStatus,
    EventActor,
    EventType,
    FeasibilityStatus,
)


class User(Base):
    """Registered student account (single seeded demo user in MVP)."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    commitments: Mapped[list["Commitment"]] = relationship(back_populates="user")
    availability_slots: Mapped[list["Availability"]] = relationship(back_populates="user")


class Commitment(Base):
    """Academic study commitment with optimistic concurrency versioning."""

    __tablename__ = "commitments"
    __table_args__ = (
        CheckConstraint("estimated_minutes > 0", name="ck_commitments_estimated_positive"),
        CheckConstraint(
            "actual_minutes IS NULL OR actual_minutes >= 0",
            name="ck_commitments_actual_non_negative",
        ),
        CheckConstraint("scheduled_end > scheduled_start", name="ck_commitments_valid_interval"),
        CheckConstraint("version >= 1", name="ck_commitments_version_positive"),
        Index("ix_commitments_user_id", "user_id"),
        Index("ix_commitments_scheduled_start", "scheduled_start"),
        Index("ix_commitments_deadline", "deadline"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    subject: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    scheduled_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    actual_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    priority: Mapped[CommitmentPriority] = mapped_column(
        SAEnum(CommitmentPriority, name="commitment_priority"),
        nullable=False,
        default=CommitmentPriority.MEDIUM,
    )
    status: Mapped[CommitmentStatus] = mapped_column(
        SAEnum(CommitmentStatus, name="commitment_status"),
        nullable=False,
        default=CommitmentStatus.PLANNED,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="commitments")
    proposals: Mapped[list["RescheduleProposal"]] = relationship(back_populates="commitment")
    events: Mapped[list["CommitmentEvent"]] = relationship(back_populates="commitment")


class Availability(Base):
    """Student-declared study availability interval stored in UTC."""

    __tablename__ = "availability"
    __table_args__ = (
        CheckConstraint("available_end > available_start", name="ck_availability_valid_interval"),
        Index("ix_availability_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    available_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    available_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="availability_slots")


class RescheduleProposal(Base):
    """Proposed schedule change evaluated by the deterministic feasibility engine."""

    __tablename__ = "reschedule_proposals"
    __table_args__ = (
        CheckConstraint("proposed_end > proposed_start", name="ck_proposals_valid_interval"),
        Index("ix_proposals_commitment_id", "commitment_id"),
        Index("ix_proposals_user_id", "user_id"),
        Index("ix_proposals_approval_status", "approval_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    commitment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("commitments.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    original_version: Mapped[int] = mapped_column(Integer, nullable=False)
    original_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    original_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    proposed_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    proposed_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    feasibility_status: Mapped[FeasibilityStatus] = mapped_column(
        SAEnum(FeasibilityStatus, name="feasibility_status"),
        nullable=False,
    )
    approval_status: Mapped[ApprovalStatus] = mapped_column(
        SAEnum(ApprovalStatus, name="approval_status"),
        nullable=False,
        default=ApprovalStatus.PENDING,
    )
    evaluation_result: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    commitment: Mapped["Commitment"] = relationship(back_populates="proposals")


class CommitmentEvent(Base):
    """Append-only audit log of all commitment and proposal lifecycle events."""

    __tablename__ = "commitment_events"
    __table_args__ = (
        Index("ix_commitment_events_commitment_id", "commitment_id"),
        Index("ix_commitment_events_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    commitment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("commitments.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[EventType] = mapped_column(
        SAEnum(EventType, name="event_type"),
        nullable=False,
    )
    actor: Mapped[EventActor] = mapped_column(
        SAEnum(EventActor, name="event_actor"),
        nullable=False,
    )
    event_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    commitment: Mapped["Commitment"] = relationship(back_populates="events")


class DailyStatusCheck(Base):
    """Tracks the first daily status check-in per user and local calendar day."""

    __tablename__ = "daily_status_checks"
    __table_args__ = (
        UniqueConstraint("user_id", "local_date", name="uq_daily_status_checks_user_date"),
        Index("ix_daily_status_checks_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    local_date: Mapped[date] = mapped_column(Date, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    first_checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
