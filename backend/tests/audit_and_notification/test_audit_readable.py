"""The audit log in words (to-do 82): names instead of ids, and sentences that say what happened."""
import uuid

import pytest

from app.modules.audit_and_notification.readable import describe_changes, headline
from tests.organization.test_employee_make_head import _hire, _sales
from tests.organization.test_move import _marketing

ADA = uuid.uuid4()
BAYO = uuid.uuid4()
NAMES = {ADA: "Ada Eze", BAYO: "Bayo Obi"}


def test_only_changed_fields_are_listed_with_names_and_plain_labels():
    changes = {
        "old": {"manager_id": str(ADA), "title": "Same", "status": "to_do"},
        "new": {"manager_id": None, "title": "Same", "status": "in_progress"},
        "reason": "moved to another role",
    }

    lines = describe_changes(changes, NAMES)

    assert lines == [
        {"label": "Manager", "before": "Ada Eze", "after": "Nobody", "is_time": False},
        {"label": "Status", "before": "To do", "after": "In progress", "is_time": False},
        {"label": "Why", "before": None, "after": "moved to another role", "is_time": False},
    ]


def test_a_raw_id_is_never_shown():
    unknown = str(uuid.uuid4())
    changes = {"old": None, "new": {"position_id": unknown, "something_else_id": unknown, "step_ids": [unknown]}}

    lines = describe_changes(changes, {})

    assert [line["after"] for line in lines] == ["(no longer available)"]


def test_times_are_marked_and_a_deletion_has_no_lines():
    due = describe_changes({"old": {"due_at": "2026-12-01T09:00:00Z"}, "new": {"due_at": "2026-12-02T09:00:00Z"}}, {})
    deleted = describe_changes({"old": {"name": "Sales"}, "new": None}, {})

    assert due[0]["label"] == "Deadline" and due[0]["is_time"] is True
    assert deleted == []


def test_a_reassignment_says_from_whom_to_whom():
    changes = {"old": {"assigned_to_employee_id": str(ADA)}, "new": {"assigned_to_employee_id": str(BAYO)}}

    sentence = headline("reassign", "task", changes, "Call Colton", NAMES)

    assert sentence == "reassigned task Call Colton from Ada Eze to Bayo Obi"


@pytest.mark.asyncio
async def test_a_move_reads_as_a_move_in_the_audit_log(client):
    headers, _, sales_role = await _sales(client, "rd1@example.com")
    _, _, writer = await _marketing(client, headers)
    bayo = await _hire(client, headers, sales_role, "Bayo")
    moved = await client.post(f"/api/v1/employees/{bayo['id']}/move", json={"position_id": writer}, headers=headers)
    assert moved.status_code == 200, moved.text

    rows = (await client.get("/api/v1/audit-log", params={"entity_type": "employee"}, headers=headers)).json()["data"]
    row = next(r for r in rows if r["action"] == "update" and r["headline"])

    assert row["headline"] == "moved employee Bayo Tester (bayo@example.com) to Writer (Marketing)"
    role_line = next(line for line in row["details"] if line["label"] == "Role")
    assert role_line["before"] == "Head of Sales (Sales)"
    assert role_line["after"] == "Writer (Marketing)"
