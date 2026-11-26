"""Concurrency race tests, original schedule snapshot tests, and commitment edit tests."""

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ConflictError, StaleVersionError
from app.db.session import SessionLocal
from app.models.enums import ApprovalStatus, EventType
from app.models.models import User
from app.schemas.domain import AvailabilityCreate, CommitmentCreate, ProposalCreate
from app.services.availability_service import set_availability
from app.services.commitment_service import create_commitment, get_commitment
from app.services.history_service import get_commitment_history
from app.services.proposal_service import approve_proposal, get_proposal, propose_reschedule

BASE_NOW = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)


def _dt(days: int, hour: int) -> datetime:
    return BASE_NOW.replace(hour=0, minute=0) + timedelta(days=days, hours=hour)


@pytest.fixture()
def race_user() -> User:
    with SessionLocal() as db:
        user = User(
            email=f"race-{uuid.uuid4()}@example.com",
            display_name="Race Student",
            timezone="UTC",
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


def test_simultaneous_competing_proposals_race(race_user: User) -> None:
    """Only one of two simultaneously approved competing proposals may succeed."""
    with SessionLocal() as db:
        c = create_commitment(
            db,
            user_id=race_user.id,
            data=CommitmentCreate(
                title="Competing DSA",
                subject="DSA",
                scheduled_start=_dt(0, 18),
                scheduled_end=_dt(0, 20),
                estimated_minutes=120,
                deadline=_dt(4, 23),
            ),
        )
        set_availability(
            db,
            user_id=race_user.id,
            data=AvailabilityCreate(available_start=_dt(1, 16), available_end=_dt(1, 22)),
        )
        p1 = propose_reschedule(
            db,
            user_id=race_user.id,
            data=ProposalCreate(
                commitment_id=c.id,
                proposed_start=_dt(1, 17),
                proposed_end=_dt(1, 19),
                reason="Slot A",
            ),
            now=BASE_NOW,
        )
        p2 = propose_reschedule(
            db,
            user_id=race_user.id,
            data=ProposalCreate(
                commitment_id=c.id,
                proposed_start=_dt(1, 19),
                proposed_end=_dt(1, 21),
                reason="Slot B",
            ),
            now=BASE_NOW,
        )

    barrier = threading.Barrier(2)

    def _approve(pid: uuid.UUID) -> str:
        with SessionLocal() as thread_db:
            barrier.wait(timeout=15)
            try:
                approve_proposal(
                    thread_db, user_id=race_user.id, proposal_id=pid, now=BASE_NOW
                )
                return "APPROVED"
            except StaleVersionError:
                return "STALE"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_approve, p1.id)
        f2 = pool.submit(_approve, p2.id)
        results = sorted([f1.result(), f2.result()])

    assert results == ["APPROVED", "STALE"]

    with SessionLocal() as db:
        final_c = get_commitment(db, user_id=race_user.id, commitment_id=c.id)
        assert final_c.version == 2
        fp1 = get_proposal(db, user_id=race_user.id, proposal_id=p1.id)
        fp2 = get_proposal(db, user_id=race_user.id, proposal_id=p2.id)
        statuses = sorted([fp1.approval_status.value, fp2.approval_status.value])
        assert statuses == ["APPROVED", "PENDING"]


def test_duplicate_approval_race(race_user: User) -> None:
    """Two simultaneous approvals of the same proposal result in 1 APPROVED and 1 ALREADY_APPROVED."""
    with SessionLocal() as db:
        c = create_commitment(
            db,
            user_id=race_user.id,
            data=CommitmentCreate(
                title="Race Duplicate",
                subject="DBMS",
                scheduled_start=_dt(0, 18),
                scheduled_end=_dt(0, 20),
                estimated_minutes=120,
                deadline=_dt(4, 23),
            ),
        )
        set_availability(
            db,
            user_id=race_user.id,
            data=AvailabilityCreate(available_start=_dt(1, 16), available_end=_dt(1, 22)),
        )
        prop = propose_reschedule(
            db,
            user_id=race_user.id,
            data=ProposalCreate(
                commitment_id=c.id,
                proposed_start=_dt(1, 18),
                proposed_end=_dt(1, 20),
                reason="Duplicate race test",
            ),
            now=BASE_NOW,
        )

    barrier = threading.Barrier(2)

    def _approve_same() -> str:
        with SessionLocal() as thread_db:
            barrier.wait(timeout=15)
            try:
                approve_proposal(
                    thread_db, user_id=race_user.id, proposal_id=prop.id, now=BASE_NOW
                )
                return "APPROVED"
            except ConflictError as exc:
                return exc.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        r1 = pool.submit(_approve_same)
        r2 = pool.submit(_approve_same)
        outcomes = sorted([r1.result(), r2.result()])

    assert outcomes == ["ALREADY_APPROVED", "APPROVED"]

    with SessionLocal() as db:
        final_c = get_commitment(db, user_id=race_user.id, commitment_id=c.id)
        assert final_c.version == 2
        # Original snapshot remains preserved on the approved proposal
        final_p = get_proposal(db, user_id=race_user.id, proposal_id=prop.id)
        assert final_p.approval_status == ApprovalStatus.APPROVED
        assert final_p.original_start == _dt(0, 18)
        assert final_p.original_end == _dt(0, 20)


def test_patch_commitment_edit_and_cors_settings(client: TestClient) -> None:
    """PATCH /api/commitments/{id} updates fields, increments version, and logs COMMITMENT_UPDATED."""
    created_id: uuid.UUID | None = None
    try:
        resp = client.post(
            "/api/commitments",
            json={
                "title": "Initial Title",
                "subject": "OS",
                "scheduled_start": _dt(10, 18).isoformat(),
                "scheduled_end": _dt(10, 20).isoformat(),
                "estimated_minutes": 120,
                "deadline": _dt(12, 23).isoformat(),
                "priority": "LOW",
            },
        )
        assert resp.status_code == 201
        created_id = uuid.UUID(resp.json()["id"])

        patch_resp = client.patch(
            f"/api/commitments/{created_id}",
            json={"title": "Updated OS Title", "estimated_minutes": 90},
        )
        assert patch_resp.status_code == 200
        body = patch_resp.json()
        assert body["title"] == "Updated OS Title"
        assert body["estimated_minutes"] == 90
        assert body["version"] == 2

        hist_resp = client.get(f"/api/commitments/{created_id}/history")
        assert hist_resp.status_code == 200
        assert [e["event_type"] for e in hist_resp.json()] == [
            EventType.COMMITMENT_CREATED.value,
            EventType.COMMITMENT_UPDATED.value,
        ]
    finally:
        if created_id is not None:
            with SessionLocal() as db:
                from app.models.models import Commitment

                db.execute(delete(Commitment).where(Commitment.id == created_id))
                db.commit()

    settings = Settings(
        database_url="postgresql+psycopg://u:p@localhost:5432/db",
        cors_origins="https://app.vercel.app, http://localhost:5173 ",
    )
    assert settings.cors_origin_list == ["https://app.vercel.app", "http://localhost:5173"]
