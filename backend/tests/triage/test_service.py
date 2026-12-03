"""The whole suggestion, from the database to the sentences, for the company in test_tasks_router."""
import uuid
from datetime import timedelta

import pytest

from app.modules.triage.service import TriageService
from tests.tasks.test_tasks_router import DEPARTMENTS, _clock_in
from tests.triage.test_repository import NOW, _add_task, _finished, _make_kpi, _ready


async def _ask(db_session, w, kpi_id=None, step_id=None, leave_out=None, department=None, due_at=None):
    department_id = uuid.UUID(department or w.dispatch)
    leave_out_id = uuid.UUID(leave_out) if leave_out else None
    return await TriageService(db_session).suggest_owners(department_id, kpi_id, step_id, leave_out_id, NOW, due_at)


async def _busy_morning(client, db_session, w, kpi):
    """Chidi: not clocked in, free, 6 similar tasks (5 on time), last given one 9 days ago.
    Bola: clocked in, 2 open tasks (1 overdue). Dana: clocked in, 4 open tasks. Tunde (head): not clocked in, free.
    """
    await _clock_in(client, w.bola, w.dana)
    chidi = w.chidi.employee_id
    for _ in range(5):
        await _add_task(db_session, w, chidi, kpi_id=kpi, **_finished(20, 21))
    await _add_task(db_session, w, chidi, kpi_id=kpi, created_at=NOW - timedelta(days=9), **_finished(10, 8))
    await _add_task(db_session, w, w.bola.employee_id, created_at=NOW - timedelta(days=1))
    await _add_task(db_session, w, w.bola.employee_id, due_at=NOW - timedelta(days=1))
    for _ in range(4):
        await _add_task(db_session, w, w.dana.employee_id)


@pytest.mark.asyncio
async def test_the_busy_morning_gives_the_top_three_with_reasons(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "sv1")
    kpi = await _make_kpi(client, w, "On-time deliveries")
    await _busy_morning(client, db_session, w, kpi)

    answer = await _ask(db_session, w, kpi_id=kpi)

    # No deadline, so not urgent: Chidi's record and empty queue put them first though not in yet. Bola (load 3)
    # is above Dana (load 4). Tunde, the head, comes after staff who have room and is cut.
    assert [s.name for s in answer.suggestions] == ["Chidi Tester", "Bola Tester", "Dana Tester"]
    chidi = answer.suggestions[0]
    assert chidi.position_title == "Officer"
    assert chidi.clocked_in is False and chidi.clocked_in_at is None
    assert chidi.reasons == [
        "Not clocked in (the task is not due soon)",
        "No open tasks",
        "Finished 6 tasks like this in the last 90 days, 5 on time",
        "Was last given a task 9 days ago",
    ]
    assert answer.suggestions[1].clocked_in is True
    assert answer.suggestions[1].clocked_in_at is not None
    assert answer.suggestions[1].reasons[1] == "2 open tasks, 1 overdue"
    assert answer.notes == []


@pytest.mark.asyncio
async def test_the_same_morning_with_a_task_due_in_two_hours(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "sv8")
    kpi = await _make_kpi(client, w, "On-time deliveries")
    await _busy_morning(client, db_session, w, kpi)

    answer = await _ask(db_session, w, kpi_id=kpi, due_at=NOW + timedelta(hours=2))

    # The two who are in come first; Chidi, free but away, follows.
    assert [s.name for s in answer.suggestions] == ["Bola Tester", "Dana Tester", "Chidi Tester"]
    assert answer.suggestions[2].reasons[0] == "Not clocked in, and the task is due soon"
    assert answer.notes == ["This task is due within 24 hours, so people who are clocked in come first."]


@pytest.mark.asyncio
async def test_the_current_owner_is_never_suggested(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "sv2")
    kpi = await _make_kpi(client, w, "On-time deliveries")
    await _busy_morning(client, db_session, w, kpi)

    answer = await _ask(db_session, w, kpi_id=kpi, leave_out=w.chidi.employee_id)

    assert "Chidi Tester" not in [s.name for s in answer.suggestions]
    assert len(answer.suggestions) == 3


@pytest.mark.asyncio
async def test_a_task_with_no_kpi_or_step_ranks_on_work_and_says_so(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "sv3")
    kpi = await _make_kpi(client, w, "On-time deliveries")
    await _busy_morning(client, db_session, w, kpi)

    answer = await _ask(db_session, w)

    # Chidi's six finished tasks no longer count, but being free still puts them ahead of Bola and Dana.
    assert [s.name for s in answer.suggestions] == ["Chidi Tester", "Bola Tester", "Dana Tester"]
    assert answer.notes == ["This task has no KPI or workflow step, so past experience is not counted."]
    for suggestion in answer.suggestions:
        assert not any("like this" in reason for reason in suggestion.reasons)


@pytest.mark.asyncio
async def test_a_company_with_no_history_still_gets_names_and_a_note(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "sv4")
    kpi = await _make_kpi(client, w, "On-time deliveries")
    await _clock_in(client, w.bola)

    answer = await _ask(db_session, w, kpi_id=kpi)

    assert len(answer.suggestions) == 3
    assert answer.suggestions[0].name == "Bola Tester"
    assert answer.notes == ["Based on clock-in and workload only: nobody has finished a similar task yet."]


@pytest.mark.asyncio
async def test_nobody_clocked_in_still_suggests_and_says_so(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "sv5")
    kpi = await _make_kpi(client, w, "On-time deliveries")
    await _add_task(db_session, w, w.chidi.employee_id, kpi_id=kpi, **_finished(20, 21))

    answer = await _ask(db_session, w, kpi_id=kpi)

    assert len(answer.suggestions) == 3
    assert all(s.reasons[0] == "Not clocked in (the task is not due soon)" for s in answer.suggestions)
    assert answer.notes == ["Nobody in this department has clocked in yet."]


@pytest.mark.asyncio
async def test_one_eligible_person_is_shown_alone_with_a_note(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "sv6")
    kpi = await _make_kpi(client, w, "On-time deliveries")
    await _clock_in(client, w.sam)

    # Sam is the only person in Sales. (The KPI belongs to Dispatch, which is fine: it is only a way to compare.)
    answer = await _ask(db_session, w, kpi_id=kpi, department=w.sales)

    assert [s.name for s in answer.suggestions] == ["Sam Tester"]
    assert "This is the only person in the department who can take this task." in answer.notes


@pytest.mark.asyncio
async def test_a_department_with_nobody_gives_an_empty_list_and_the_reason(client, monkeypatch, db_session):
    w, repo = await _ready(client, monkeypatch, db_session, "sv7")
    empty = (await client.post(DEPARTMENTS, json={"name": "Legal"}, headers=w.hr)).json()["id"]

    answer = await _ask(db_session, w, department=empty)

    assert answer.suggestions == []
    assert answer.notes == ["Nobody in this department can take this task: no active person with a login works there."]
