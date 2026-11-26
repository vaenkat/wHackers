"""Deterministic Python feasibility engine (zero LLM calls)."""

from datetime import datetime

from app.core.time_utils import (
    ensure_utc,
    interval_is_covered,
    intervals_overlap,
    merge_intervals,
    subtract_intervals,
    utc_now,
)
from app.models.enums import CommitmentStatus, FeasibilityStatus
from app.models.models import Availability, Commitment
from app.schemas.domain import (
    FeasibilityConflict,
    FeasibilityResult,
    FeasibilityWarning,
)

ACTIVE_STATUSES = {CommitmentStatus.PLANNED, CommitmentStatus.IN_PROGRESS}
DEFAULT_MAX_SESSION_MINUTES = 480


def _remaining_minutes(commitment: Commitment) -> int:
    actual = commitment.actual_minutes or 0
    return max(0, commitment.estimated_minutes - actual)


def _clip_intervals(
    intervals: list[tuple[datetime, datetime]],
    window_start: datetime,
    window_end: datetime,
) -> list[tuple[datetime, datetime]]:
    """Clip intervals to [window_start, window_end]."""
    clipped: list[tuple[datetime, datetime]] = []
    for s, e in intervals:
        cs = max(ensure_utc(s), window_start)
        ce = min(ensure_utc(e), window_end)
        if ce > cs:
            clipped.append((cs, ce))
    return clipped


def evaluate_feasibility(
    *,
    target_commitment: Commitment,
    proposed_start: datetime,
    proposed_end: datetime,
    all_commitments: list[Commitment],
    availability_slots: list[Availability],
    now: datetime | None = None,
    max_session_minutes: int = DEFAULT_MAX_SESSION_MINUTES,
) -> FeasibilityResult:
    """Deterministically evaluate whether a proposed reschedule is feasible."""
    current_time = ensure_utc(now) if now is not None else utc_now()
    p_start = ensure_utc(proposed_start)
    p_end = ensure_utc(proposed_end)
    deadline = ensure_utc(target_commitment.deadline)

    conflicts: list[FeasibilityConflict] = []
    warnings: list[FeasibilityWarning] = []

    # 1. Invalid scheduling checks (hard conflicts)
    if p_end <= p_start:
        conflicts.append(
            FeasibilityConflict(
                code="INVALID_INTERVAL",
                message="Proposed end time must be after proposed start time.",
            )
        )
    if p_start < current_time:
        conflicts.append(
            FeasibilityConflict(
                code="PAST_TIME",
                message="Proposed start time is in the past.",
            )
        )
    proposed_minutes = int((p_end - p_start).total_seconds() // 60)
    if proposed_minutes > max_session_minutes:
        conflicts.append(
            FeasibilityConflict(
                code="SESSION_LIMIT_EXCEEDED",
                message=(
                    f"Proposed session ({proposed_minutes} min) exceeds "
                    f"maximum limit ({max_session_minutes} min)."
                ),
            )
        )
    if p_end > deadline:
        conflicts.append(
            FeasibilityConflict(
                code="PAST_DEADLINE",
                message="Proposed end time is after the commitment deadline.",
            )
        )

    # 2. Missing workload or availability data -> INSUFFICIENT_DATA
    if target_commitment.estimated_minutes is None or target_commitment.estimated_minutes <= 0:
        return FeasibilityResult(
            is_feasible=False,
            status=FeasibilityStatus.INSUFFICIENT_DATA,
            conflicts=conflicts,
            warnings=warnings,
            remaining_workload_minutes=0,
            available_capacity_minutes=0,
            workload_slack_minutes=0,
            explanation="Missing estimated effort for the target commitment.",
        )

    avail_intervals = [(a.available_start, a.available_end) for a in availability_slots]
    future_avail = _clip_intervals(avail_intervals, current_time, deadline)
    if not avail_intervals or (deadline > current_time and not future_avail):
        return FeasibilityResult(
            is_feasible=False,
            status=FeasibilityStatus.INSUFFICIENT_DATA,
            conflicts=conflicts,
            warnings=warnings,
            remaining_workload_minutes=_remaining_minutes(target_commitment),
            available_capacity_minutes=0,
            workload_slack_minutes=-_remaining_minutes(target_commitment),
            explanation="No declared study availability found before the commitment deadline.",
        )

    # 3. Availability conflict check (hard conflict)
    merged_avail = merge_intervals(avail_intervals)
    if p_end > p_start and not interval_is_covered(p_start, p_end, merged_avail):
        conflicts.append(
            FeasibilityConflict(
                code="OUTSIDE_AVAILABILITY",
                message="Proposed session falls outside declared study availability.",
            )
        )

    # 4. Commitment overlap check against other active commitments (hard conflict)
    other_active = [
        c
        for c in all_commitments
        if c.id != target_commitment.id and c.status in ACTIVE_STATUSES
    ]
    for other in other_active:
        if p_end > p_start and intervals_overlap(
            p_start, p_end, other.scheduled_start, other.scheduled_end
        ):
            conflicts.append(
                FeasibilityConflict(
                    code="COMMITMENT_OVERLAP",
                    message=(
                        f"Overlaps with active commitment '{other.title}' "
                        f"({other.subject})."
                    ),
                    conflicting_commitment_id=other.id,
                    conflicting_title=other.title,
                )
            )

    # 5. Deadline workload capacity calculation
    relevant_commitments = [
        c for c in other_active if ensure_utc(c.deadline) <= deadline
    ] + [target_commitment]
    remaining_workload = sum(_remaining_minutes(c) for c in relevant_commitments)

    occupied_intervals = _clip_intervals(
        [(c.scheduled_start, c.scheduled_end) for c in other_active],
        current_time,
        deadline,
    )
    available_capacity = subtract_intervals(future_avail, occupied_intervals)
    workload_slack = available_capacity - remaining_workload

    if workload_slack < 0:
        warnings.append(
            FeasibilityWarning(
                code="INSUFFICIENT_CAPACITY",
                message=(
                    f"Remaining workload ({remaining_workload} min) exceeds "
                    f"available capacity ({available_capacity} min) by "
                    f"{abs(workload_slack)} min before the deadline."
                ),
            )
        )

    if conflicts:
        status = FeasibilityStatus.INFEASIBLE
        is_feasible = False
        explanation = "; ".join(c.message for c in conflicts)
    elif warnings:
        status = FeasibilityStatus.FEASIBLE
        is_feasible = True
        explanation = (
            "No hard scheduling conflicts, but capacity warnings require acknowledgement: "
            + "; ".join(w.message for w in warnings)
        )
    else:
        status = FeasibilityStatus.FEASIBLE
        is_feasible = True
        explanation = (
            f"Proposal fits availability with {workload_slack} minutes of workload slack."
        )

    return FeasibilityResult(
        is_feasible=is_feasible,
        status=status,
        conflicts=conflicts,
        warnings=warnings,
        remaining_workload_minutes=remaining_workload,
        available_capacity_minutes=available_capacity,
        workload_slack_minutes=workload_slack,
        explanation=explanation,
    )
