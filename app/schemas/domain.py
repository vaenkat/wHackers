"""Typed Pydantic v2 schemas shared across services, REST API, and MCP."""

import uuid
from datetime import date as dt_date, datetime, time as dt_time
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import (
    ApprovalStatus,
    CommitmentPriority,
    CommitmentStatus,
    EventActor,
    EventType,
    FeasibilityStatus,
)


class CommitmentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    subject: str = Field(min_length=1, max_length=120)
    description: str | None = None
    scheduled_start: datetime
    scheduled_end: datetime
    estimated_minutes: int = Field(gt=0)
    deadline: datetime
    priority: CommitmentPriority = CommitmentPriority.MEDIUM

    @model_validator(mode="after")
    def validate_interval(self) -> "CommitmentCreate":
        if self.scheduled_end <= self.scheduled_start:
            raise ValueError("scheduled_end must be after scheduled_start.")
        return self


class CommitmentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    subject: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    estimated_minutes: int | None = Field(default=None, gt=0)
    deadline: datetime | None = None
    priority: CommitmentPriority | None = None


class CommitmentFilter(BaseModel):
    start_date: dt_date | None = None
    end_date: dt_date | None = None
    subject: str | None = None
    status: CommitmentStatus | None = None


class CommitmentOutcomeInput(BaseModel):
    outcome: CommitmentStatus
    actual_minutes: int | None = Field(default=None, ge=0)
    notes: str | None = None

    @model_validator(mode="after")
    def validate_supported_outcome(self) -> "CommitmentOutcomeInput":
        allowed = {
            CommitmentStatus.IN_PROGRESS,
            CommitmentStatus.COMPLETED,
            CommitmentStatus.MISSED,
        }
        if self.outcome not in allowed:
            raise ValueError("outcome must be IN_PROGRESS, COMPLETED, or MISSED.")
        return self


class CommitmentCancelInput(BaseModel):
    reason: str = Field(min_length=1)


class CommitmentCompleteInput(BaseModel):
    actual_minutes: int | None = Field(default=None, ge=0)
    note: str | None = None


class DailyStatusCounts(BaseModel):
    planned: int
    in_progress: int
    completed: int
    missed: int
    cancelled: int
    due_today: int
    overdue_unfinished: int


class CommitmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    subject: str
    description: str | None
    scheduled_start: datetime
    scheduled_end: datetime
    deadline: datetime
    estimated_minutes: int
    actual_minutes: int | None
    priority: CommitmentPriority
    status: CommitmentStatus
    version: int
    created_at: datetime
    updated_at: datetime


class DailyStatusOutput(BaseModel):
    local_date: dt_date
    timezone: str
    is_first_check_today: bool
    reminder_message: str | None = None
    scheduled_today: list[CommitmentRead]
    due_today: list[CommitmentRead]
    overdue_unfinished: list[CommitmentRead]
    counts: DailyStatusCounts
    workload_summary: str


class AvailabilityCreate(BaseModel):
    """Create availability via explicit UTC datetimes or local date + start/end time."""

    available_start: datetime | None = None
    available_end: datetime | None = None
    date: dt_date | None = None
    start_time: dt_time | None = None
    end_time: dt_time | None = None

    @model_validator(mode="after")
    def validate_inputs(self) -> "AvailabilityCreate":
        has_utc = self.available_start is not None and self.available_end is not None
        has_local = (
            self.date is not None and self.start_time is not None and self.end_time is not None
        )
        if not has_utc and not has_local:
            raise ValueError(
                "Provide either (available_start, available_end) or (date, start_time, end_time)."
            )
        if has_utc and self.available_end <= self.available_start:  # type: ignore[operator]
            raise ValueError("available_end must be after available_start.")
        if has_local and self.end_time <= self.start_time:  # type: ignore[operator]
            raise ValueError("end_time must be after start_time.")
        return self


class AvailabilityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    available_start: datetime
    available_end: datetime
    created_at: datetime


class FeasibilityConflict(BaseModel):
    code: str
    message: str
    conflicting_commitment_id: uuid.UUID | None = None
    conflicting_title: str | None = None


class FeasibilityWarning(BaseModel):
    code: str
    message: str


class FeasibilityResult(BaseModel):
    is_feasible: bool
    status: FeasibilityStatus
    conflicts: list[FeasibilityConflict] = Field(default_factory=list)
    warnings: list[FeasibilityWarning] = Field(default_factory=list)
    remaining_workload_minutes: int
    available_capacity_minutes: int
    workload_slack_minutes: int
    explanation: str


class ProposalCreate(BaseModel):
    commitment_id: uuid.UUID
    proposed_start: datetime
    proposed_end: datetime
    reason: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_interval(self) -> "ProposalCreate":
        if self.proposed_end <= self.proposed_start:
            raise ValueError("proposed_end must be after proposed_start.")
        return self


class ProposalApproveInput(BaseModel):
    acknowledge_warnings: bool = False


class ProposalRejectInput(BaseModel):
    reason: str | None = None


class ProposalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    commitment_id: uuid.UUID
    user_id: uuid.UUID
    original_version: int
    original_start: datetime | None = None
    original_end: datetime | None = None
    proposed_start: datetime
    proposed_end: datetime
    reason: str
    feasibility_status: FeasibilityStatus
    approval_status: ApprovalStatus
    evaluation_result: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    expires_at: datetime


class CommitmentEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    commitment_id: uuid.UUID
    user_id: uuid.UUID
    event_type: EventType
    actor: EventActor
    event_data: dict[str, Any]
    created_at: datetime
