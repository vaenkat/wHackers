"""Phase 3 tests for the 12 REST endpoints, 10 MCP v2 tools, and REST+MCP parity."""

import json
import uuid
from datetime import UTC, datetime, timedelta

import anyio
import pytest
from fastapi.testclient import TestClient
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import delete

from app.db.session import SessionLocal
from app.mcp.server import mcp
from app.models.enums import ApprovalStatus, CommitmentStatus, FeasibilityStatus
from app.models.models import Availability, Commitment


def _future_dt(days: int, hour: int) -> datetime:
    base = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return base + timedelta(days=days, hours=hour)


async def _call_tool(name: str, args: dict) -> dict:
    res = await mcp.call_tool(name, args)
    assert not res.is_error, f"MCP tool {name} returned error: {res.content}"
    assert res.structured_content is not None
    return res.structured_content


def test_mcp_lists_all_15_tools() -> None:
    """MCP server exposes all 15 specification tools."""
    async def _list() -> list[str]:
        tools = await mcp.list_tools()
        return sorted(t.name for t in tools)

    names = anyio.run(_list)
    assert names == sorted(
        [
            "create_commitment",
            "get_commitments",
            "get_commitment",
            "get_availability",
            "set_availability",
            "propose_reschedule",
            "check_schedule_feasibility",
            "get_proposal",
            "record_outcome",
            "get_commitment_history",
            "start_commitment",
            "complete_commitment",
            "cancel_commitment",
            "update_commitment",
            "get_daily_status",
        ]
    )


def test_rest_endpoints_and_mcp_parity_flow(client: TestClient) -> None:
    """Verify REST + MCP share state, enforce Integrity Gate, and clean up test records."""
    created_commitment_ids: list[uuid.UUID] = []
    created_availability_ids: list[uuid.UUID] = []

    day1 = _future_dt(2, 0).date().isoformat()
    day2 = _future_dt(3, 0).date().isoformat()
    deadline_iso = _future_dt(5, 23).isoformat()

    try:
        # 1. MCP creates two commitments and sets availability
        async def _mcp_setup() -> tuple[str, str]:
            dsa_res = await _call_tool(
                "create_commitment",
                {
                    "title": "MCP DSA Session",
                    "subject": "DSA",
                    "scheduled_start": _future_dt(1, 18).isoformat(),
                    "scheduled_end": _future_dt(1, 20).isoformat(),
                    "estimated_minutes": 120,
                    "deadline": deadline_iso,
                    "priority": "HIGH",
                },
            )
            dbms_res = await _call_tool(
                "create_commitment",
                {
                    "title": "MCP DBMS Session",
                    "subject": "DBMS",
                    "scheduled_start": _future_dt(2, 18).isoformat(),
                    "scheduled_end": _future_dt(2, 20).isoformat(),
                    "estimated_minutes": 120,
                    "deadline": deadline_iso,
                    "priority": "MEDIUM",
                },
            )
            avail_res = await _call_tool(
                "set_availability",
                {"date": day1, "start_time": "17:00:00", "end_time": "23:00:00"},
            )
            created_availability_ids.append(uuid.UUID(avail_res["id"]))

            # Also check get_availability via MCP
            avail_list = await _call_tool(
                "get_availability", {"start_date": day1, "end_date": day2}
            )
            assert len(avail_list["intervals"]) >= 1

            return str(dsa_res["commitment_id"]), str(dbms_res["commitment_id"])

        dsa_id, dbms_id = anyio.run(_mcp_setup)
        created_commitment_ids.extend([uuid.UUID(dsa_id), uuid.UUID(dbms_id)])

        # 2. REST lists & retrieves the commitments created via MCP
        list_resp = client.get("/api/commitments", params={"subject": "DSA"})
        assert list_resp.status_code == 200
        assert any(item["id"] == dsa_id for item in list_resp.json())

        get_resp = client.get(f"/api/commitments/{dsa_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["version"] == 1

        # 3. REST sets additional availability and verifies GET /api/availability
        avail_post = client.post(
            "/api/availability",
            json={
                "available_start": _future_dt(3, 17).isoformat(),
                "available_end": _future_dt(3, 21).isoformat(),
            },
        )
        assert avail_post.status_code == 201
        created_availability_ids.append(uuid.UUID(avail_post.json()["id"]))
        avail_get = client.get("/api/availability")
        assert avail_get.status_code == 200

        # 4. Mark DSA missed via REST outcome endpoint
        out_resp = client.post(
            f"/api/commitments/{dsa_id}/outcome",
            json={"outcome": "MISSED", "notes": "Overslept"},
        )
        assert out_resp.status_code == 200
        assert out_resp.json()["status"] == CommitmentStatus.MISSED

        # 5. MCP check_schedule_feasibility & propose_reschedule detect DBMS overlap
        async def _mcp_propose_conflict_then_feasible() -> tuple[str, str]:
            dry_run = await _call_tool(
                "check_schedule_feasibility",
                {
                    "commitment_id": dsa_id,
                    "proposed_start": _future_dt(2, 18).isoformat(),
                    "proposed_end": _future_dt(2, 20).isoformat(),
                },
            )
            assert dry_run["is_feasible"] is False
            assert dry_run["status"] == FeasibilityStatus.INFEASIBLE

            conflict_prop = await _call_tool(
                "propose_reschedule",
                {
                    "commitment_id": dsa_id,
                    "proposed_start": _future_dt(2, 18).isoformat(),
                    "proposed_end": _future_dt(2, 20).isoformat(),
                    "reason": "Move to Tuesday evening",
                },
            )
            assert conflict_prop["feasibility_status"] == FeasibilityStatus.INFEASIBLE
            assert conflict_prop["approval_status"] == ApprovalStatus.PENDING

            feasible_prop = await _call_tool(
                "propose_reschedule",
                {
                    "commitment_id": dsa_id,
                    "proposed_start": _future_dt(3, 18).isoformat(),
                    "proposed_end": _future_dt(3, 20).isoformat(),
                    "reason": "Move to Wednesday free slot",
                },
            )
            assert feasible_prop["feasibility_status"] == FeasibilityStatus.FEASIBLE
            return str(conflict_prop["proposal_id"]), str(feasible_prop["proposal_id"])

        conflict_prop_id, feasible_prop_id = anyio.run(_mcp_propose_conflict_then_feasible)

        # 6. REST cannot approve the infeasible proposal (409), can reject it
        bad_approve = client.post(f"/api/proposals/{conflict_prop_id}/approve")
        assert bad_approve.status_code == 409

        reject_resp = client.post(
            f"/api/proposals/{conflict_prop_id}/reject",
            json={"reason": "Conflicts with DBMS"},
        )
        assert reject_resp.status_code == 200
        assert reject_resp.json()["approval_status"] == ApprovalStatus.REJECTED

        # 7. REST lists, retrieves, and approves the feasible proposal
        list_props = client.get("/api/proposals", params={"status": "PENDING"})
        assert list_props.status_code == 200
        assert any(p["id"] == feasible_prop_id for p in list_props.json())

        get_prop = client.get(f"/api/proposals/{feasible_prop_id}")
        assert get_prop.status_code == 200

        approve_resp = client.post(
            f"/api/proposals/{feasible_prop_id}/approve",
            json={"acknowledge_warnings": True},
        )
        assert approve_resp.status_code == 200
        assert approve_resp.json()["approval_status"] == ApprovalStatus.APPROVED

        # 8. REST & MCP see the exact same updated commitment and history
        rest_history = client.get(f"/api/commitments/{dsa_id}/history")
        assert rest_history.status_code == 200

        async def _mcp_verify_final() -> None:
            mcp_c = await _call_tool("get_commitment", {"commitment_id": dsa_id})
            assert mcp_c["status"] == CommitmentStatus.PLANNED
            assert mcp_c["version"] == 3

            mcp_list = await _call_tool("get_commitments", {"subject": "DSA"})
            assert any(item["id"] == dsa_id for item in mcp_list["commitments"])

            mcp_prop = await _call_tool("get_proposal", {"proposal_id": feasible_prop_id})
            assert mcp_prop["approval_status"] == ApprovalStatus.APPROVED

            mcp_hist = await _call_tool(
                "get_commitment_history", {"commitment_id": dsa_id}
            )
            assert len(mcp_hist["events"]) == len(rest_history.json())
            assert mcp_hist["events"][0]["event_type"] == "COMMITMENT_CREATED"
            assert mcp_hist["events"][-1]["event_type"] == "RESCHEDULE_APPROVED"

            mcp_out = await _call_tool(
                "record_outcome",
                {"commitment_id": dsa_id, "outcome": "COMPLETED", "actual_minutes": 115},
            )
            assert mcp_out["status"] == CommitmentStatus.COMPLETED

            with pytest.raises(ToolError):
                await mcp.call_tool("get_commitment", {"commitment_id": "not-a-uuid"})

        anyio.run(_mcp_verify_final)

        # 9. Verify REST POST /api/proposals also works directly
        p_resp = client.post(
            "/api/proposals",
            json={
                "commitment_id": dbms_id,
                "proposed_start": _future_dt(3, 17).isoformat(),
                "proposed_end": _future_dt(3, 19).isoformat(),
                "reason": "REST proposal check",
            },
        )
        assert p_resp.status_code == 201
    finally:
        with SessionLocal() as db:
            if created_commitment_ids:
                db.execute(delete(Commitment).where(Commitment.id.in_(created_commitment_ids)))
            if created_availability_ids:
                db.execute(delete(Availability).where(Availability.id.in_(created_availability_ids)))
            db.commit()
