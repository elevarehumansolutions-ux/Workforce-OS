"""The suggestion's reads, tested against the real database and its row security.

The company is the one from tests/tasks/test_tasks_router.py: Tunde (head), Chidi, Bola and Dana in Dispatch,
Sam in Sales. Everyone has a login.
"""
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import update

from app.modules.tasks.models import Task
from app.modules.tenancy_identity.models import Membership
from app.modules.triage.repository import TriageRepository
from tests.conftest import set_org_context
from tests.tasks.test_tasks_router import EMPLOYEES, KPIS, _clock_in, _world
from tests.workflow.test_step_add import _add
from tests.workflow.test_template_list import _create

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)


async def _ready(client, monkeypatch, db_session, tag):
    """A company, and a repository that reads as that company."""
    w = await _world(client, monkeypatch, tag)
    await set_org_context(db_session, w.owner["organization"]["id"])
    return w, TriageRepository(db_session)


def _first_names(people) -> list[str]:
    return sorted(employee.first_name for employee, title in people)


async def _add_task(db_session, w, employee_id, **changes) -> Task:
    """Put a Dispatch task straight into the table (default: open, held by the employee, due next week)."""
    fields = {
        "organization_id": uuid.UUID(w.owner["organization"]["id"]),
        "department_id": uuid.UUID(w.dispatch),
        "title": "A task",
        "status": "open",
        "due_at": NOW + timedelta(days=7),
        # Created a month before NOW, so the date never depends on the real clock.
        "created_at": NOW - timedelta(days=30),
        "assigned_to_employee_id": uuid.UUID(employee_id) if employee_id else None,
    }
    fields.update(changes)
    task = Task(**fields)
    db_session.add(task)
    await db_session.flush()
    return task


@pytest.mark.asyncio
async def test_eligible_people_are_the_departments_own_staff_with_a_title(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "tr1")

    people = await repo.list_eligible_people(uuid.UUID(w.dispatch), None)

    assert _first_names(people) == ["Bola", "Chidi", "Dana", "Tunde"]
    assert {title for employee, title in people} == {"Officer"}


@pytest.mark.asyncio
async def test_the_current_owner_is_left_out(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "tr2")

    people = await repo.list_eligible_people(uuid.UUID(w.dispatch), uuid.UUID(w.chidi.employee_id))

    assert _first_names(people) == ["Bola", "Dana", "Tunde"]


@pytest.mark.asyncio
async def test_an_offboarded_employee_is_not_listed(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "tr3")
    offboarded = await client.post(f"{EMPLOYEES}/{w.bola.employee_id}/offboard", headers=w.hr)
    assert offboarded.status_code == 200, offboarded.text

    people = await repo.list_eligible_people(uuid.UUID(w.dispatch), None)

    assert "Bola" not in _first_names(people)


@pytest.mark.asyncio
async def test_an_employee_with_no_login_is_not_listed(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "tr4")
    # Tunde works in Dispatch, so his role is a Dispatch role.
    position = (await client.get(f"{EMPLOYEES}/{w.tunde.employee_id}", headers=w.hr)).json()["position_id"]
    created = await client.post(
        EMPLOYEES,
        json={"position_id": position, "first_name": "Nologin", "last_name": "Tester",
              "work_email": "nologin_tr4@example.com", "start_date": "2026-01-01"},
        headers=w.hr,
    )
    assert created.status_code == 200, created.text

    people = await repo.list_eligible_people(uuid.UUID(w.dispatch), None)

    assert "Nologin" not in _first_names(people)


@pytest.mark.asyncio
async def test_a_person_whose_login_was_deactivated_is_not_listed(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "tr5")
    await db_session.execute(
        update(Membership).where(Membership.user_id == uuid.UUID(w.dana.user_id)).values(deactivated_at=NOW)
    )

    people = await repo.list_eligible_people(uuid.UUID(w.dispatch), None)

    assert "Dana" not in _first_names(people)


@pytest.mark.asyncio
async def test_another_companys_people_never_appear(client, monkeypatch, db_session):
    mine, repo = await _ready(client, monkeypatch, db_session, "tr6")
    other = await _world(client, monkeypatch, "tr6b")
    # Reading as the first company again: the second company's department and people must be invisible.
    await set_org_context(db_session, mine.owner["organization"]["id"])

    their_department = await repo.list_eligible_people(uuid.UUID(other.dispatch), None)
    my_department = await repo.list_eligible_people(uuid.UUID(mine.dispatch), None)

    assert their_department == []
    assert len(my_department) == 4
    other_ids = {other.chidi.employee_id, other.bola.employee_id, other.dana.employee_id, other.tunde.employee_id}
    assert not other_ids & {str(employee.id) for employee, title in my_department}


@pytest.mark.asyncio
async def test_the_department_head_is_found_and_a_headless_department_gives_none(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "tr6c")

    assert await repo.get_department_head_id(uuid.UUID(w.dispatch)) == uuid.UUID(w.tunde.employee_id)
    assert await repo.get_department_head_id(uuid.UUID(w.sales)) is None


@pytest.mark.asyncio
async def test_clock_in_times_only_for_people_clocked_in_now(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "tr7")
    await _clock_in(client, w.chidi)
    everyone = [uuid.UUID(p.employee_id) for p in (w.chidi, w.bola, w.dana)]

    times = await repo.get_clock_in_times(everyone)

    assert list(times.keys()) == [uuid.UUID(w.chidi.employee_id)]


@pytest.mark.asyncio
async def test_a_person_who_clocked_out_is_not_clocked_in(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "tr8")
    await _clock_in(client, w.chidi)
    out = await client.post("/api/v1/attendance/clock-out", headers=w.chidi.h)
    assert out.status_code == 200, out.text

    times = await repo.get_clock_in_times([uuid.UUID(w.chidi.employee_id)])

    assert times == {}


@pytest.mark.asyncio
async def test_open_task_counts_include_overdue_and_skip_finished_and_cancelled(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "tr9")
    bola = w.bola.employee_id
    await _add_task(db_session, w, bola)                                             # open, due next week
    await _add_task(db_session, w, bola, status="in_progress", due_at=NOW - timedelta(days=1))  # overdue
    await _add_task(db_session, w, bola, status="completed", completed_at=NOW)       # finished: not counted
    await _add_task(db_session, w, bola, status="cancelled", cancel_reason="Not needed")  # cancelled: not counted

    counts = await repo.get_open_task_counts([uuid.UUID(bola), uuid.UUID(w.chidi.employee_id)], NOW)

    assert counts == {uuid.UUID(bola): (2, 1)}


@pytest.mark.asyncio
async def test_a_blocked_task_is_open_but_never_overdue(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "tr10")
    bola = w.bola.employee_id
    await _add_task(db_session, w, bola, due_at=NOW - timedelta(days=2), blocked_since=NOW - timedelta(days=1))

    counts = await repo.get_open_task_counts([uuid.UUID(bola)], NOW)

    assert counts == {uuid.UUID(bola): (1, 0)}


async def _make_kpi(client, w, name) -> uuid.UUID:
    created = await client.post(KPIS, json={"department_id": w.dispatch, "name": name, "weight": 50}, headers=w.hr)
    assert created.status_code == 200, created.text
    return uuid.UUID(created.json()["id"])


def _finished(due_days_ago, completed_days_ago, **changes) -> dict:
    """The fields of a completed task, with its deadline and completion given as days before NOW."""
    return {
        "status": "completed",
        "due_at": NOW - timedelta(days=due_days_ago),
        "completed_at": NOW - timedelta(days=completed_days_ago),
        **changes,
    }


@pytest.mark.asyncio
async def test_similar_task_counts_by_kpi_with_the_real_deadline(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "tr11")
    chidi = w.chidi.employee_id
    kpi = await _make_kpi(client, w, "On-time deliveries")
    other_kpi = await _make_kpi(client, w, "Paperwork")
    await _add_task(db_session, w, chidi, kpi_id=kpi, **_finished(20, 21))                  # on time
    await _add_task(db_session, w, chidi, kpi_id=kpi, **_finished(10, 8))                   # late
    await _add_task(db_session, w, chidi, kpi_id=kpi,
                    **_finished(30, 27, approved_blocked_seconds=3 * 86400))                # late, but a 3-day block was approved
    await _add_task(db_session, w, chidi, kpi_id=kpi, **_finished(200, 199))                # too old: outside the 90 days
    await _add_task(db_session, w, chidi, kpi_id=other_kpi, **_finished(20, 21))            # another KPI
    await _add_task(db_session, w, chidi, kpi_id=kpi, **_finished(1, 1, due_at=None))       # no deadline: cannot be judged
    await _add_task(db_session, w, chidi, kpi_id=kpi, status="cancelled", cancel_reason="Not needed")

    counts = await repo.get_similar_task_counts([uuid.UUID(chidi)], kpi, None, NOW - timedelta(days=90))

    assert counts == {uuid.UUID(chidi): (3, 2)}


@pytest.mark.asyncio
async def test_similar_task_counts_by_workflow_step_when_there_is_no_kpi(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "tr12")
    chidi = w.chidi.employee_id
    template = await _create(client, w.hr, "Client Onboarding", w.dispatch)
    step = (await _add(client, w.hr, template["id"], "Dispatch the goods", w.dispatch)).json()["id"]
    other_step = (await _add(client, w.hr, template["id"], "Invoice", w.dispatch)).json()["id"]
    await _add_task(db_session, w, chidi, workflow_step_id=uuid.UUID(step), **_finished(20, 21))
    await _add_task(db_session, w, chidi, workflow_step_id=uuid.UUID(other_step), **_finished(20, 21))

    counts = await repo.get_similar_task_counts([uuid.UUID(chidi)], None, uuid.UUID(step), NOW - timedelta(days=90))

    assert counts == {uuid.UUID(chidi): (1, 1)}


@pytest.mark.asyncio
async def test_with_neither_kpi_nor_step_nothing_is_compared(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "tr13")
    await _add_task(db_session, w, w.chidi.employee_id, **_finished(20, 21))

    counts = await repo.get_similar_task_counts([uuid.UUID(w.chidi.employee_id)], None, None, NOW - timedelta(days=90))

    assert counts == {}


@pytest.mark.asyncio
async def test_last_task_date_is_the_newest_one_and_missing_for_a_new_joiner(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "tr14")
    older = await _add_task(db_session, w, w.chidi.employee_id, created_at=NOW - timedelta(days=9))
    newer = await _add_task(db_session, w, w.chidi.employee_id, created_at=NOW - timedelta(days=2))

    dates = await repo.get_last_task_dates([uuid.UUID(w.chidi.employee_id), uuid.UUID(w.bola.employee_id)])

    assert dates == {uuid.UUID(w.chidi.employee_id): newer.created_at}
    assert older.created_at < newer.created_at
