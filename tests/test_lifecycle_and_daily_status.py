"""Tests for task lifecycle, commitment editing guards, and daily status check-ins."""

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import anyio
import pytest
from fastapi.testclient import TestClient
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import delete

from app.core.exceptions import ConflictError, NotFoundError
from app.db.session import SessionLocal
from app.mcp.server import mcp
from app.models.enums import CommitmentPriority, CommitmentStatus, EventType
from app.models.models import Commitment, User
from app.schemas.domain import CommitmentCreate, CommitmentUpdate
from app.services.commitment_service import (
    cancel_commitment,
    complete_commitment,
    create_commitment,
    start_commitment,
    update_commitment,
)
from app.services.daily_status_service import get_daily_status
from app.services.history_service import get_commitment_history


@pytest.fixture()
def lifecycle_user() -> User:
    with SessionLocal() as db:
        user = User(
            email=f"life-{uuid.uuid4()}@example.com",
            display_name="Lifecycle Student",
            timezone="Asia/Kolkata",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    try:
        yield user
    finally:
        with SessionLocal() as db:
            db.execute(delete(User).where(User.id == user.id))
            db.commit()


@pytest.fixture()
def other_lifecycle_user() -> User:
    with SessionLocal() as db:
        user = User(
            email=f"life-other-{uuid.uuid4()}@example.com",
            display_name="Other Student",
            timezone="America/New_York",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    try:
        yield user
    finally:
        with SessionLocal() as db:
            db.execute(delete(User).where(User.id == user.id))
            db.commit()


def test_start_complete_idempotency_and_actual_effort(lifecycle_user: User) -> None:
    now = datetime(2026, 11, 26, 10, 0, tzinfo=UTC)
    with SessionLocal() as db:
        c = create_commitment(
            db,
            user_id=lifecycle_user.id,
            data=CommitmentCreate(
                title="OS Lab",
                subject="OS",
                scheduled_start=now + timedelta(hours=1),
                scheduled_end=now + timedelta(hours=3),
                estimated_minutes=120,
                deadline=now + timedelta(days=2),
            ),
        )
        started = start_commitment(db, user_id=lifecycle_user.id, commitment_id=c.id)
        assert started.status == CommitmentStatus.IN_PROGRESS
        assert started.version == 2

        # Duplicate start is idempotent
        started_again = start_commitment(db, user_id=lifecycle_user.id, commitment_id=c.id)
        assert started_again.status == CommitmentStatus.IN_PROGRESS
        assert started_again.version == 2

        completed = complete_commitment(
            db,
            user_id=lifecycle_user.id,
            commitment_id=c.id,
            actual_minutes=95,
            note="Finished early",
        )
        assert completed.status == CommitmentStatus.COMPLETED
        assert completed.actual_minutes == 95
        assert completed.version == 3

        # Duplicate completion is idempotent
        completed_again = complete_commitment(
            db, user_id=lifecycle_user.id, commitment_id=c.id, actual_minutes=150
        )
        assert completed_again.actual_minutes == 95
        assert completed_again.version == 3

        # Cannot start a completed commitment
        with pytest.raises(ConflictError) as exc_info:
            start_commitment(db, user_id=lifecycle_user.id, commitment_id=c.id)
        assert exc_info.value.code == "INVALID_STATUS_TRANSITION"

        # PLANNED -> COMPLETED directly (forgot to start)
        c2 = create_commitment(
            db,
            user_id=lifecycle_user.id,
            data=CommitmentCreate(
                title="Direct Complete",
                subject="Math",
                scheduled_start=now + timedelta(hours=4),
                scheduled_end=now + timedelta(hours=5),
                estimated_minutes=60,
                deadline=now + timedelta(days=2),
            ),
        )
        direct = complete_commitment(
            db, user_id=lifecycle_user.id, commitment_id=c2.id, actual_minutes=55
        )
        assert direct.status == CommitmentStatus.COMPLETED
        assert direct.actual_minutes == 55


def test_cancel_and_history_and_edit_guard(lifecycle_user: User) -> None:
    now = datetime(2026, 11, 26, 10, 0, tzinfo=UTC)
    with SessionLocal() as db:
        c = create_commitment(
            db,
            user_id=lifecycle_user.id,
            data=CommitmentCreate(
                title="Networks",
                subject="CN",
                scheduled_start=now + timedelta(hours=1),
                scheduled_end=now + timedelta(hours=3),
                estimated_minutes=120,
                deadline=now + timedelta(days=2),
            ),
        )
        edited = update_commitment(
            db,
            user_id=lifecycle_user.id,
            commitment_id=c.id,
            data=CommitmentUpdate(
                title="Computer Networks",
                priority=CommitmentPriority.HIGH,
                estimated_minutes=90,
            ),
        )
        assert edited.title == "Computer Networks"
        assert edited.priority == CommitmentPriority.HIGH
        assert edited.version == 2

        # Schedule time changes must go through the Integrity Gate
        with pytest.raises(ConflictError) as exc_info:
            update_commitment(
                db,
                user_id=lifecycle_user.id,
                commitment_id=c.id,
                data=CommitmentUpdate(scheduled_start=now + timedelta(hours=5)),
            )
        assert exc_info.value.code == "SCHEDULE_CHANGE_REQUIRES_INTEGRITY_GATE"

        cancelled = cancel_commitment(
            db,
            user_id=lifecycle_user.id,
            commitment_id=c.id,
            reason="Lecture postponed",
        )
        assert cancelled.status == CommitmentStatus.CANCELLED
        assert cancelled.version == 3

        # Idempotent cancel
        cancelled_again = cancel_commitment(
            db, user_id=lifecycle_user.id, commitment_id=c.id, reason="Ignored"
        )
        assert cancelled_again.version == 3

        history = get_commitment_history(db, user_id=lifecycle_user.id, commitment_id=c.id)
        assert [e.event_type for e in history] == [
            EventType.COMMITMENT_CREATED,
            EventType.COMMITMENT_UPDATED,
            EventType.COMMITMENT_CANCELLED,
        ]


def test_daily_status_timezone_midnight_and_concurrency(
    lifecycle_user: User, other_lifecycle_user: User
) -> None:
    # 2026-11-26 20:00 UTC is 2026-11-27 01:30 IST (Asia/Kolkata)
    # and 2026-11-26 15:00 EST (America/New_York)
    check_instant = datetime(2026, 11, 26, 20, 0, tzinfo=UTC)

    with SessionLocal() as db:
        # Overdue unfinished (due 2026-11-25 IST)
        create_commitment(
            db,
            user_id=lifecycle_user.id,
            data=CommitmentCreate(
                title="Overdue Task",
                subject="DSA",
                scheduled_start=datetime(2026, 11, 25, 10, 0, tzinfo=UTC),
                scheduled_end=datetime(2026, 11, 25, 12, 0, tzinfo=UTC),
                estimated_minutes=60,
                deadline=datetime(2026, 11, 25, 18, 0, tzinfo=UTC),
            ),
        )
        # Scheduled & due on 2026-11-27 IST
        create_commitment(
            db,
            user_id=lifecycle_user.id,
            data=CommitmentCreate(
                title="Today IST Task",
                subject="DBMS",
                scheduled_start=datetime(2026, 11, 27, 6, 0, tzinfo=UTC),
                scheduled_end=datetime(2026, 11, 27, 8, 0, tzinfo=UTC),
                estimated_minutes=90,
                deadline=datetime(2026, 11, 27, 15, 0, tzinfo=UTC),
            ),
        )
        # Other user's commitment must never leak
        create_commitment(
            db,
            user_id=other_lifecycle_user.id,
            data=CommitmentCreate(
                title="NY User Task",
                subject="Art",
                scheduled_start=datetime(2026, 11, 26, 18, 0, tzinfo=UTC),
                scheduled_end=datetime(2026, 11, 26, 19, 0, tzinfo=UTC),
                estimated_minutes=60,
                deadline=datetime(2026, 11, 26, 22, 0, tzinfo=UTC),
            ),
        )

    # Concurrent first-check race on lifecycle_user
    barrier = threading.Barrier(2)

    def _call_status() -> tuple[bool, str | None, str]:
        with SessionLocal() as thread_db:
            barrier.wait(timeout=15)
            res = get_daily_status(thread_db, user_id=lifecycle_user.id, now=check_instant)
            return res.is_first_check_today, res.reminder_message, res.local_date.isoformat()

    with ThreadPoolExecutor(max_workers=2) as pool:
        r1 = pool.submit(_call_status)
        r2 = pool.submit(_call_status)
        outcomes = [r1.result(), r2.result()]

    first_flags = sorted([o[0] for o in outcomes])
    assert first_flags == [False, True]
    assert all(o[2] == "2026-11-27" for o in outcomes)
    reminders = [o[1] for o in outcomes if o[1] is not None]
    assert len(reminders) == 1

    with SessionLocal() as db:
        # Subsequent call on same local day has no reminder
        subsequent = get_daily_status(db, user_id=lifecycle_user.id, now=check_instant)
        assert subsequent.is_first_check_today is False
        assert subsequent.reminder_message is None
        assert len(subsequent.scheduled_today) == 1
        assert len(subsequent.due_today) == 1
        assert len(subsequent.overdue_unfinished) == 1
        assert subsequent.counts.planned == 1

        # Cross-user timezone check: America/New_York is still 2026-11-26 at 20:00 UTC
        ny_status = get_daily_status(db, user_id=other_lifecycle_user.id, now=check_instant)
        assert ny_status.local_date.isoformat() == "2026-11-26"
        assert ny_status.is_first_check_today is True
        assert [c.title for c in ny_status.scheduled_today] == ["NY User Task"]

        # Cross-user isolation on lifecycle actions
        ist_task_id = subsequent.scheduled_today[0].id
        with pytest.raises(NotFoundError):
            start_commitment(db, user_id=other_lifecycle_user.id, commitment_id=ist_task_id)


def test_mcp_and_rest_lifecycle_tools(client: TestClient) -> None:
    """Verify new MCP tools (start/complete/cancel/update/get_daily_status) and REST endpoints."""
    created_ids: list[uuid.UUID] = []
    now = datetime.now(UTC).replace(microsecond=0)
    try:
        async def _mcp_flow() -> str:
            _, _ = None, None
            c_res = await mcp.call_tool(
                "create_commitment",
                {
                    "title": "MCP Lifecycle Test",
                    "subject": "AI",
                    "scheduled_start": (now + timedelta(hours=1)).isoformat(),
                    "scheduled_end": (now + timedelta(hours=2)).isoformat(),
                    "estimated_minutes": 60,
                    "deadline": (now + timedelta(days=1)).isoformat(),
                },
            )
            assert not c_res.is_error
            cid = str(c_res.structured_content["commitment_id"])
            created_ids.append(uuid.UUID(cid))

            up = await mcp.call_tool(
                "update_commitment", {"commitment_id": cid, "title": "MCP Lifecycle Updated"}
            )
            assert not up.is_error and up.structured_content["title"] == "MCP Lifecycle Updated"

            st = await mcp.call_tool("start_commitment", {"commitment_id": cid})
            assert not st.is_error and st.structured_content["status"] == "IN_PROGRESS"

            comp = await mcp.call_tool(
                "complete_commitment",
                {"commitment_id": cid, "actual_minutes": 50, "note": "Done via MCP"},
            )
            assert not comp.is_error and comp.structured_content["status"] == "COMPLETED"

            # Cancelling a completed commitment returns ToolError
            bad_cancel = await mcp.call_tool(
                "cancel_commitment", {"commitment_id": cid, "reason": "Too late"}
            )
            assert bad_cancel is not None  # ToolError raised below if invalid

            ds = await mcp.call_tool("get_daily_status", {})
            assert not ds.is_error and "workload_summary" in ds.structured_content
            return cid

        with pytest.raises(ToolError):
            anyio.run(_mcp_flow)

        # Verify REST /start, /cancel, and /daily-status
        c2 = client.post(
            "/api/commitments",
            json={
                "title": "REST Cancel Test",
                "subject": "DB",
                "scheduled_start": (now + timedelta(hours=3)).isoformat(),
                "scheduled_end": (now + timedelta(hours=4)).isoformat(),
                "estimated_minutes": 60,
                "deadline": (now + timedelta(days=1)).isoformat(),
            },
        )
        assert c2.status_code == 201
        c2_id = c2.json()["id"]
        created_ids.append(uuid.UUID(c2_id))

        assert client.post(f"/api/commitments/{c2_id}/start").status_code == 200
        cancel_resp = client.post(
            f"/api/commitments/{c2_id}/cancel", json={"reason": "Class cancelled"}
        )
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["status"] == "CANCELLED"
        assert client.get("/api/daily-status").status_code == 200
    finally:
        if created_ids:
            with SessionLocal() as db:
                db.execute(delete(Commitment).where(Commitment.id.in_(created_ids)))
                db.commit()
