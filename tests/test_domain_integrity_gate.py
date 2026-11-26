"""Phase 2 unit tests covering all 15 Commitment Integrity Gate requirements."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, StaleVersionError
from app.db.session import SessionLocal
from app.models.enums import (
    ApprovalStatus,
    CommitmentPriority,
    CommitmentStatus,
    EventType,
    FeasibilityStatus,
)
from app.models.models import Commitment, User
from app.schemas.domain import (
    AvailabilityCreate,
    CommitmentCreate,
    CommitmentOutcomeInput,
    ProposalCreate,
)
from app.services.availability_service import set_availability
from app.services.commitment_service import (
    create_commitment,
    get_commitment,
    record_outcome,
)
from app.services.feasibility_engine import evaluate_feasibility
from app.services.history_service import get_commitment_history
from app.services.proposal_service import (
    approve_proposal,
    check_schedule_feasibility,
    propose_reschedule,
    reject_proposal,
)

BASE_NOW = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)


@pytest.fixture()
def db_session() -> Session:
    with SessionLocal() as db:
        yield db


@pytest.fixture()
def test_user(db_session: Session) -> User:
    user = User(
        email=f"test-{uuid.uuid4()}@example.com",
        display_name="Test Student",
        timezone="UTC",
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    try:
        yield user
    finally:
        db_session.rollback()
        db_session.execute(delete(User).where(User.id == user.id))
        db_session.commit()


@pytest.fixture()
def other_user(db_session: Session) -> User:
    user = User(
        email=f"other-{uuid.uuid4()}@example.com",
        display_name="Other Student",
        timezone="UTC",
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    try:
        yield user
    finally:
        db_session.rollback()
        db_session.execute(delete(User).where(User.id == user.id))
        db_session.commit()


def _dt(day_offset: int, hour: int, minute: int = 0) -> datetime:
    return BASE_NOW.replace(hour=0, minute=0) + timedelta(days=day_offset, hours=hour, minutes=minute)


def test_1_valid_commitment_creation(db_session: Session, test_user: User) -> None:
    c = create_commitment(
        db_session,
        user_id=test_user.id,
        data=CommitmentCreate(
            title="DSA Graphs",
            subject="DSA",
            scheduled_start=_dt(0, 18),
            scheduled_end=_dt(0, 20),
            estimated_minutes=120,
            deadline=_dt(3, 23),
            priority=CommitmentPriority.HIGH,
        ),
    )
    assert c.status == CommitmentStatus.PLANNED
    assert c.version == 1
    history = get_commitment_history(db_session, user_id=test_user.id, commitment_id=c.id)
    assert [e.event_type for e in history] == [EventType.COMMITMENT_CREATED]


def test_2_invalid_commitment_duration() -> None:
    with pytest.raises(PydanticValidationError):
        CommitmentCreate(
            title="Bad Duration",
            subject="DSA",
            scheduled_start=_dt(0, 18),
            scheduled_end=_dt(0, 20),
            estimated_minutes=0,
            deadline=_dt(3, 23),
        )
    with pytest.raises(PydanticValidationError):
        CommitmentCreate(
            title="Bad Interval",
            subject="DSA",
            scheduled_start=_dt(0, 20),
            scheduled_end=_dt(0, 18),
            estimated_minutes=60,
            deadline=_dt(3, 23),
        )


def test_3_and_4_availability_check(db_session: Session, test_user: User) -> None:
    c = create_commitment(
        db_session,
        user_id=test_user.id,
        data=CommitmentCreate(
            title="DSA",
            subject="DSA",
            scheduled_start=_dt(0, 18),
            scheduled_end=_dt(0, 20),
            estimated_minutes=120,
            deadline=_dt(3, 23),
        ),
    )
    set_availability(
        db_session,
        user_id=test_user.id,
        data=AvailabilityCreate(available_start=_dt(1, 16), available_end=_dt(1, 21)),
    )

    inside = check_schedule_feasibility(
        db_session,
        user_id=test_user.id,
        commitment_id=c.id,
        proposed_start=_dt(1, 18),
        proposed_end=_dt(1, 20),
        now=BASE_NOW,
    )
    assert inside.is_feasible is True
    assert inside.status == FeasibilityStatus.FEASIBLE

    outside = check_schedule_feasibility(
        db_session,
        user_id=test_user.id,
        commitment_id=c.id,
        proposed_start=_dt(1, 10),
        proposed_end=_dt(1, 12),
        now=BASE_NOW,
    )
    assert outside.is_feasible is False
    assert outside.status == FeasibilityStatus.INFEASIBLE
    assert any(conf.code == "OUTSIDE_AVAILABILITY" for conf in outside.conflicts)


def test_5_overlapping_commitments(db_session: Session, test_user: User) -> None:
    dsa = create_commitment(
        db_session,
        user_id=test_user.id,
        data=CommitmentCreate(
            title="DSA",
            subject="DSA",
            scheduled_start=_dt(0, 18),
            scheduled_end=_dt(0, 20),
            estimated_minutes=120,
            deadline=_dt(3, 23),
        ),
    )
    dbms = create_commitment(
        db_session,
        user_id=test_user.id,
        data=CommitmentCreate(
            title="DBMS",
            subject="DBMS",
            scheduled_start=_dt(1, 18),
            scheduled_end=_dt(1, 20),
            estimated_minutes=120,
            deadline=_dt(3, 23),
        ),
    )
    set_availability(
        db_session,
        user_id=test_user.id,
        data=AvailabilityCreate(available_start=_dt(1, 17), available_end=_dt(1, 22)),
    )

    result = check_schedule_feasibility(
        db_session,
        user_id=test_user.id,
        commitment_id=dsa.id,
        proposed_start=_dt(1, 18),
        proposed_end=_dt(1, 20),
        now=BASE_NOW,
    )
    assert result.is_feasible is False
    assert result.status == FeasibilityStatus.INFEASIBLE
    assert any(
        conf.code == "COMMITMENT_OVERLAP" and conf.conflicting_commitment_id == dbms.id
        for conf in result.conflicts
    )


def test_6_insufficient_workload_capacity_warning_and_override(
    db_session: Session, test_user: User
) -> None:
    c = create_commitment(
        db_session,
        user_id=test_user.id,
        data=CommitmentCreate(
            title="Heavy Project",
            subject="SE",
            scheduled_start=_dt(0, 18),
            scheduled_end=_dt(0, 20),
            estimated_minutes=300,
            deadline=_dt(2, 22),
        ),
    )
    set_availability(
        db_session,
        user_id=test_user.id,
        data=AvailabilityCreate(available_start=_dt(1, 18), available_end=_dt(1, 20)),
    )

    proposal = propose_reschedule(
        db_session,
        user_id=test_user.id,
        data=ProposalCreate(
            commitment_id=c.id,
            proposed_start=_dt(1, 18),
            proposed_end=_dt(1, 20),
            reason="Need to move session",
        ),
        now=BASE_NOW,
    )
    assert proposal.feasibility_status == FeasibilityStatus.FEASIBLE
    assert proposal.evaluation_result["workload_slack_minutes"] < 0
    assert len(proposal.evaluation_result["warnings"]) == 1

    # Cannot approve without explicit warning acknowledgement
    with pytest.raises(ConflictError) as exc_info:
        approve_proposal(
            db_session,
            user_id=test_user.id,
            proposal_id=proposal.id,
            acknowledge_warnings=False,
            now=BASE_NOW,
        )
    assert exc_info.value.code == "WARNINGS_UNACKNOWLEDGED"

    # Succeeds when user explicitly acknowledges warnings
    approved, updated = approve_proposal(
        db_session,
        user_id=test_user.id,
        proposal_id=proposal.id,
        acknowledge_warnings=True,
        now=BASE_NOW,
    )
    assert approved.approval_status == ApprovalStatus.APPROVED
    assert updated.scheduled_start == _dt(1, 18)


def test_7_and_8_feasible_and_infeasible_reschedule(
    db_session: Session, test_user: User
) -> None:
    dsa = create_commitment(
        db_session,
        user_id=test_user.id,
        data=CommitmentCreate(
            title="DSA",
            subject="DSA",
            scheduled_start=_dt(0, 18),
            scheduled_end=_dt(0, 20),
            estimated_minutes=120,
            deadline=_dt(3, 23),
        ),
    )
    create_commitment(
        db_session,
        user_id=test_user.id,
        data=CommitmentCreate(
            title="DBMS",
            subject="DBMS",
            scheduled_start=_dt(1, 18),
            scheduled_end=_dt(1, 20),
            estimated_minutes=120,
            deadline=_dt(3, 23),
        ),
    )
    set_availability(
        db_session,
        user_id=test_user.id,
        data=AvailabilityCreate(available_start=_dt(1, 17), available_end=_dt(1, 23)),
    )
    set_availability(
        db_session,
        user_id=test_user.id,
        data=AvailabilityCreate(available_start=_dt(2, 17), available_end=_dt(2, 22)),
    )

    infeasible = propose_reschedule(
        db_session,
        user_id=test_user.id,
        data=ProposalCreate(
            commitment_id=dsa.id,
            proposed_start=_dt(1, 18),
            proposed_end=_dt(1, 20),
            reason="Try Tuesday 6-8",
        ),
        now=BASE_NOW,
    )
    assert infeasible.feasibility_status == FeasibilityStatus.INFEASIBLE
    with pytest.raises(ConflictError) as exc_info:
        approve_proposal(
            db_session, user_id=test_user.id, proposal_id=infeasible.id, now=BASE_NOW
        )
    assert exc_info.value.code == "INFEASIBLE_PROPOSAL"

    feasible = propose_reschedule(
        db_session,
        user_id=test_user.id,
        data=ProposalCreate(
            commitment_id=dsa.id,
            proposed_start=_dt(1, 20),
            proposed_end=_dt(1, 22),
            reason="Move after DBMS",
        ),
        now=BASE_NOW,
    )
    assert feasible.feasibility_status == FeasibilityStatus.FEASIBLE


def test_9_missing_workload_information_returns_insufficient_data(
    db_session: Session, test_user: User
) -> None:
    c = create_commitment(
        db_session,
        user_id=test_user.id,
        data=CommitmentCreate(
            title="No Avail",
            subject="Math",
            scheduled_start=_dt(0, 18),
            scheduled_end=_dt(0, 20),
            estimated_minutes=120,
            deadline=_dt(3, 23),
        ),
    )
    # No availability declared -> INSUFFICIENT_DATA
    no_avail = check_schedule_feasibility(
        db_session,
        user_id=test_user.id,
        commitment_id=c.id,
        proposed_start=_dt(1, 18),
        proposed_end=_dt(1, 20),
        now=BASE_NOW,
    )
    assert no_avail.is_feasible is False
    assert no_avail.status == FeasibilityStatus.INSUFFICIENT_DATA

    # Missing effort on in-memory commitment -> INSUFFICIENT_DATA
    fake_commitment = Commitment(
        id=uuid.uuid4(),
        user_id=test_user.id,
        title="Unestimated",
        subject="Math",
        scheduled_start=_dt(0, 18),
        scheduled_end=_dt(0, 20),
        deadline=_dt(3, 23),
        estimated_minutes=0,
        status=CommitmentStatus.PLANNED,
        version=1,
    )
    no_effort = evaluate_feasibility(
        target_commitment=fake_commitment,
        proposed_start=_dt(1, 18),
        proposed_end=_dt(1, 20),
        all_commitments=[],
        availability_slots=[],
        now=BASE_NOW,
    )
    assert no_effort.is_feasible is False
    assert no_effort.status == FeasibilityStatus.INSUFFICIENT_DATA


def test_10_rejected_proposal_leaves_original_unchanged(
    db_session: Session, test_user: User
) -> None:
    c = create_commitment(
        db_session,
        user_id=test_user.id,
        data=CommitmentCreate(
            title="DSA",
            subject="DSA",
            scheduled_start=_dt(0, 18),
            scheduled_end=_dt(0, 20),
            estimated_minutes=120,
            deadline=_dt(3, 23),
        ),
    )
    set_availability(
        db_session,
        user_id=test_user.id,
        data=AvailabilityCreate(available_start=_dt(1, 18), available_end=_dt(1, 22)),
    )
    proposal = propose_reschedule(
        db_session,
        user_id=test_user.id,
        data=ProposalCreate(
            commitment_id=c.id,
            proposed_start=_dt(1, 18),
            proposed_end=_dt(1, 20),
            reason="Reschedule",
        ),
        now=BASE_NOW,
    )
    rejected = reject_proposal(
        db_session, user_id=test_user.id, proposal_id=proposal.id, reason="Not needed"
    )
    assert rejected.approval_status == ApprovalStatus.REJECTED

    unchanged = get_commitment(db_session, user_id=test_user.id, commitment_id=c.id)
    assert unchanged.scheduled_start == _dt(0, 18)
    assert unchanged.scheduled_end == _dt(0, 20)
    assert unchanged.version == 1


def test_11_and_12_approval_updates_commitment_and_appends_history(
    db_session: Session, test_user: User
) -> None:
    c = create_commitment(
        db_session,
        user_id=test_user.id,
        data=CommitmentCreate(
            title="DSA",
            subject="DSA",
            scheduled_start=_dt(0, 18),
            scheduled_end=_dt(0, 20),
            estimated_minutes=120,
            deadline=_dt(3, 23),
        ),
    )
    record_outcome(
        db_session,
        user_id=test_user.id,
        commitment_id=c.id,
        data=CommitmentOutcomeInput(outcome=CommitmentStatus.MISSED),
    )
    set_availability(
        db_session,
        user_id=test_user.id,
        data=AvailabilityCreate(available_start=_dt(1, 18), available_end=_dt(1, 22)),
    )
    proposal = propose_reschedule(
        db_session,
        user_id=test_user.id,
        data=ProposalCreate(
            commitment_id=c.id,
            proposed_start=_dt(1, 19),
            proposed_end=_dt(1, 21),
            reason="Recover missed session",
        ),
        now=BASE_NOW,
    )
    approved, updated = approve_proposal(
        db_session, user_id=test_user.id, proposal_id=proposal.id, now=BASE_NOW
    )
    assert approved.approval_status == ApprovalStatus.APPROVED
    assert updated.scheduled_start == _dt(1, 19)
    assert updated.scheduled_end == _dt(1, 21)
    assert updated.status == CommitmentStatus.PLANNED
    assert updated.version == 3

    history = get_commitment_history(db_session, user_id=test_user.id, commitment_id=c.id)
    assert [e.event_type for e in history] == [
        EventType.COMMITMENT_CREATED,
        EventType.COMMITMENT_MISSED,
        EventType.RESCHEDULE_PROPOSED,
        EventType.RESCHEDULE_EVALUATED,
        EventType.RESCHEDULE_APPROVED,
    ]


def test_13_stale_proposal_version_rejected(
    db_session: Session, test_user: User
) -> None:
    c = create_commitment(
        db_session,
        user_id=test_user.id,
        data=CommitmentCreate(
            title="DSA",
            subject="DSA",
            scheduled_start=_dt(0, 18),
            scheduled_end=_dt(0, 20),
            estimated_minutes=120,
            deadline=_dt(3, 23),
        ),
    )
    set_availability(
        db_session,
        user_id=test_user.id,
        data=AvailabilityCreate(available_start=_dt(1, 18), available_end=_dt(1, 22)),
    )
    proposal = propose_reschedule(
        db_session,
        user_id=test_user.id,
        data=ProposalCreate(
            commitment_id=c.id,
            proposed_start=_dt(1, 18),
            proposed_end=_dt(1, 20),
            reason="Move",
        ),
        now=BASE_NOW,
    )
    # Mutate commitment version after proposal was created
    record_outcome(
        db_session,
        user_id=test_user.id,
        commitment_id=c.id,
        data=CommitmentOutcomeInput(outcome=CommitmentStatus.IN_PROGRESS, actual_minutes=30),
    )
    with pytest.raises(StaleVersionError):
        approve_proposal(
            db_session, user_id=test_user.id, proposal_id=proposal.id, now=BASE_NOW
        )


def test_14_duplicate_approval_rejected(db_session: Session, test_user: User) -> None:
    c = create_commitment(
        db_session,
        user_id=test_user.id,
        data=CommitmentCreate(
            title="DSA",
            subject="DSA",
            scheduled_start=_dt(0, 18),
            scheduled_end=_dt(0, 20),
            estimated_minutes=120,
            deadline=_dt(3, 23),
        ),
    )
    set_availability(
        db_session,
        user_id=test_user.id,
        data=AvailabilityCreate(available_start=_dt(1, 18), available_end=_dt(1, 22)),
    )
    proposal = propose_reschedule(
        db_session,
        user_id=test_user.id,
        data=ProposalCreate(
            commitment_id=c.id,
            proposed_start=_dt(1, 18),
            proposed_end=_dt(1, 20),
            reason="Move",
        ),
        now=BASE_NOW,
    )
    approve_proposal(db_session, user_id=test_user.id, proposal_id=proposal.id, now=BASE_NOW)

    with pytest.raises(ConflictError) as exc_info:
        approve_proposal(
            db_session, user_id=test_user.id, proposal_id=proposal.id, now=BASE_NOW
        )
    assert exc_info.value.code == "ALREADY_APPROVED"


def test_15_user_isolation(
    db_session: Session, test_user: User, other_user: User
) -> None:
    c = create_commitment(
        db_session,
        user_id=test_user.id,
        data=CommitmentCreate(
            title="Private DSA",
            subject="DSA",
            scheduled_start=_dt(0, 18),
            scheduled_end=_dt(0, 20),
            estimated_minutes=120,
            deadline=_dt(3, 23),
        ),
    )
    with pytest.raises(NotFoundError):
        get_commitment(db_session, user_id=other_user.id, commitment_id=c.id)
    with pytest.raises(NotFoundError):
        get_commitment_history(db_session, user_id=other_user.id, commitment_id=c.id)
