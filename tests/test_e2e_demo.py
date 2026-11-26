"""Phase 5 End-to-End Test matching §11 and §12 (DSA / DBMS / Math Demo Scenario)."""

import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import anyio
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db.session import SessionLocal
from app.mcp.server import mcp
from app.models.enums import ApprovalStatus, CommitmentStatus, FeasibilityStatus
from app.models.models import Availability, Commitment


DEMO_TZ = ZoneInfo("Asia/Kolkata")


def _day(days_ahead: int, hour: int) -> datetime:
    base = datetime.now(DEMO_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    return base + timedelta(days=days_ahead, hours=hour)


async def _call_tool(name: str, args: dict) -> dict:
    res = await mcp.call_tool(name, args)
    assert not res.is_error, f"MCP tool {name} failed: {res.content}"
    assert res.structured_content is not None
    return res.structured_content


def test_e2e_mvp_demo_scenario(client: TestClient) -> None:
    """Execute the complete 9-step E2E demo workflow across MCP and REST."""
    created_commitment_ids: list[uuid.UUID] = []
    created_availability_ids: list[uuid.UUID] = []

    mon = _day(1, 0).date().isoformat()
    tue = _day(2, 0).date().isoformat()
    wed = _day(3, 0).date().isoformat()
    thu = _day(4, 0).date().isoformat()
    dsa_deadline = _day(4, 23).isoformat()

    try:
        # 1 & 2. Create 3 commitments (DSA, DBMS, Math) and 4 evening availability windows
        async def _setup() -> tuple[str, str, str]:
            dsa = await _call_tool(
                "create_commitment",
                {
                    "title": "DSA Study Session",
                    "subject": "DSA",
                    "scheduled_start": _day(1, 18).isoformat(),
                    "scheduled_end": _day(1, 20).isoformat(),
                    "estimated_minutes": 120,
                    "deadline": dsa_deadline,
                    "priority": "HIGH",
                },
            )
            dbms = await _call_tool(
                "create_commitment",
                {
                    "title": "DBMS Study Session",
                    "subject": "DBMS",
                    "scheduled_start": _day(2, 18).isoformat(),
                    "scheduled_end": _day(2, 20).isoformat(),
                    "estimated_minutes": 120,
                    "deadline": _day(5, 23).isoformat(),
                    "priority": "MEDIUM",
                },
            )
            math = await _call_tool(
                "create_commitment",
                {
                    "title": "Mathematics Study Session",
                    "subject": "Mathematics",
                    "scheduled_start": _day(3, 17).isoformat(),
                    "scheduled_end": _day(3, 19).isoformat(),
                    "estimated_minutes": 120,
                    "deadline": _day(5, 23).isoformat(),
                    "priority": "MEDIUM",
                },
            )
            for d in (mon, tue, wed, thu):
                av = await _call_tool(
                    "set_availability",
                    {"date": d, "start_time": "17:00:00", "end_time": "22:00:00"},
                )
                created_availability_ids.append(uuid.UUID(av["id"]))

            return (
                str(dsa["commitment_id"]),
                str(dbms["commitment_id"]),
                str(math["commitment_id"]),
            )

        dsa_id, dbms_id, math_id = anyio.run(_setup)
        created_commitment_ids.extend([uuid.UUID(dsa_id), uuid.UUID(dbms_id), uuid.UUID(math_id)])

        # 3. Mark Monday's DSA session as MISSED
        miss_resp = client.post(
            f"/api/commitments/{dsa_id}/outcome",
            json={"outcome": "MISSED", "notes": "Missed Monday session"},
        )
        assert miss_resp.status_code == 200
        assert miss_resp.json()["status"] == CommitmentStatus.MISSED

        # 4 & 5. AI requests reschedule to Tuesday 6-8 PM -> detects DBMS conflict
        async def _propose_conflict_and_alt() -> tuple[str, str]:
            infeasible = await _call_tool(
                "propose_reschedule",
                {
                    "commitment_id": dsa_id,
                    "proposed_start": _day(2, 18).isoformat(),
                    "proposed_end": _day(2, 20).isoformat(),
                    "reason": "Move missed DSA session to Tuesday evening",
                },
            )
            assert infeasible["feasibility_status"] == FeasibilityStatus.INFEASIBLE
            assert any(c["code"] == "COMMITMENT_OVERLAP" for c in infeasible["conflicts"])

            # 6. AI proposes feasible alternative (Tuesday 8-10 PM)
            feasible = await _call_tool(
                "propose_reschedule",
                {
                    "commitment_id": dsa_id,
                    "proposed_start": _day(2, 20).isoformat(),
                    "proposed_end": _day(2, 22).isoformat(),
                    "reason": "Alternative Tuesday 8-10 PM slot after DBMS",
                },
            )
            assert feasible["feasibility_status"] == FeasibilityStatus.FEASIBLE
            return str(infeasible["proposal_id"]), str(feasible["proposal_id"])

        infeasible_id, feasible_id = anyio.run(_propose_conflict_and_alt)

        # Infeasible proposal cannot be approved
        assert client.post(f"/api/proposals/{infeasible_id}/approve").status_code == 409

        # 7. Student approves feasible alternative on dashboard
        approve_resp = client.post(
            f"/api/proposals/{feasible_id}/approve",
            json={"acknowledge_warnings": True},
        )
        assert approve_resp.status_code == 200
        assert approve_resp.json()["approval_status"] == ApprovalStatus.APPROVED

        # 8 & 9. Retrieve updated state & complete history via MCP
        async def _verify_mcp_final() -> None:
            updated = await _call_tool("get_commitment", {"commitment_id": dsa_id})
            assert updated["status"] == CommitmentStatus.PLANNED
            assert updated["version"] == 3

            history = await _call_tool("get_commitment_history", {"commitment_id": dsa_id})
            event_types = [e["event_type"] for e in history["events"]]
            assert event_types[0] == "COMMITMENT_CREATED"
            assert "COMMITMENT_MISSED" in event_types
            assert "RESCHEDULE_PROPOSED" in event_types
            assert "RESCHEDULE_EVALUATED" in event_types
            assert event_types[-1] == "RESCHEDULE_APPROVED"

        anyio.run(_verify_mcp_final)
    finally:
        with SessionLocal() as db:
            if created_commitment_ids:
                db.execute(delete(Commitment).where(Commitment.id.in_(created_commitment_ids)))
            if created_availability_ids:
                db.execute(delete(Availability).where(Availability.id.in_(created_availability_ids)))
            db.commit()
