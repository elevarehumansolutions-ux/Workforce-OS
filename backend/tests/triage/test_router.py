"""GET /triage/suggestions: who may ask, what is refused, and the shape of the answer."""
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from tests.tasks.test_tasks_router import EMPLOYEES, _auth_header, _member, _world
from tests.triage.test_repository import _add_task, _finished, _make_kpi
from tests.workflow.test_step_add import _add
from tests.workflow.test_template_list import _create

URL = "/api/v1/triage/suggestions"


async def _get(client, headers, **params):
    return await client.get(URL, params=params, headers=headers)


@pytest.mark.asyncio
async def test_hr_gets_suggestions_with_reasons_and_no_score(client, monkeypatch):
    w = await _world(client, monkeypatch, "rt1")

    answer = await _get(client, w.hr, department_id=w.dispatch)

    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert len(body["suggestions"]) == 3
    first = body["suggestions"][0]
    assert set(first.keys()) == {
        "employee_id", "name", "position_title", "is_department_head", "clocked_in", "clocked_in_at", "reasons",
    }
    assert first["reasons"][0] in ("Clocked in", "Not clocked in (the task is not due soon)")
    assert "This task has no KPI or workflow step, so past experience is not counted." in body["notes"]


@pytest.mark.asyncio
async def test_the_departments_head_and_its_manager_may_ask(client, monkeypatch):
    w = await _world(client, monkeypatch, "rt2")

    head = await _get(client, w.tunde.h, department_id=w.dispatch)
    manager = await _get(client, w.dana.h, department_id=w.dispatch)

    assert head.status_code == 200, head.text
    assert manager.status_code == 200, manager.text


@pytest.mark.asyncio
async def test_everyone_else_is_refused(client, monkeypatch):
    w = await _world(client, monkeypatch, "rt3")
    position = (await client.get(f"{EMPLOYEES}/{w.sam.employee_id}", headers=w.hr)).json()["position_id"]
    executive = await _member(client, monkeypatch, w.hr, "rt3_exec@example.com", "business_executive", position, "Ngozi")

    refused = {
        "an ordinary employee": await _get(client, w.chidi.h, department_id=w.dispatch),
        "a manager of another department": await _get(client, w.sam.h, department_id=w.dispatch),
        "an executive": await _get(client, executive.h, department_id=w.dispatch),
    }

    for who, answer in refused.items():
        assert answer.status_code == 403, f"{who}: {answer.status_code} {answer.text}"
        assert answer.json()["code"] == "PERMISSION_DENIED"


@pytest.mark.asyncio
async def test_a_manager_may_ask_about_their_own_department_only(client, monkeypatch):
    w = await _world(client, monkeypatch, "rt4")

    own = await _get(client, w.sam.h, department_id=w.sales)

    assert own.status_code == 200, own.text
    assert [s["name"] for s in own.json()["suggestions"]] == ["Sam Tester"]


@pytest.mark.asyncio
async def test_you_must_be_signed_in(client, monkeypatch):
    w = await _world(client, monkeypatch, "rt5")

    answer = await client.get(URL, params={"department_id": w.dispatch})

    assert answer.status_code in (401, 403)


@pytest.mark.asyncio
async def test_a_missing_department_id_is_refused_as_bad_input(client, monkeypatch):
    w = await _world(client, monkeypatch, "rt6")

    answer = await _get(client, w.hr)

    assert answer.status_code == 422


@pytest.mark.asyncio
async def test_unknown_ids_are_404_and_so_is_another_companys_department(client, monkeypatch):
    mine = await _world(client, monkeypatch, "rt7")
    other = await _world(client, monkeypatch, "rt7b")
    # Signing in as the second company's people changed nothing for the first: use the first company's HR header.
    nothing = str(uuid.uuid4())

    unknown_department = await _get(client, mine.hr, department_id=nothing)
    their_department = await _get(client, mine.hr, department_id=other.dispatch)
    unknown_kpi = await _get(client, mine.hr, department_id=mine.dispatch, kpi_id=nothing)
    unknown_step = await _get(client, mine.hr, department_id=mine.dispatch, workflow_step_id=nothing)
    unknown_task = await _get(client, mine.hr, department_id=mine.dispatch, task_id=nothing)

    assert unknown_department.status_code == 404
    assert unknown_department.json()["code"] == "DEPARTMENT_NOT_FOUND"
    assert their_department.status_code == 404
    assert unknown_kpi.status_code == 404
    assert unknown_kpi.json()["code"] == "KPI_NOT_FOUND"
    assert unknown_step.status_code == 404
    assert unknown_task.status_code == 404
    assert unknown_task.json()["code"] == "TASK_NOT_FOUND"


@pytest.mark.asyncio
async def test_with_a_task_the_current_owner_is_left_out(client, monkeypatch, db_session):
    w = await _world(client, monkeypatch, "rt8")
    task = await _add_task(db_session, w, w.chidi.employee_id)

    answer = await _get(client, w.hr, department_id=w.dispatch, task_id=str(task.id))

    assert answer.status_code == 200, answer.text
    names = [s["name"] for s in answer.json()["suggestions"]]
    assert "Chidi Tester" not in names
    assert len(names) == 3


@pytest.mark.asyncio
async def test_a_task_from_another_department_is_not_found_for_this_one(client, monkeypatch, db_session):
    w = await _world(client, monkeypatch, "rt9")
    task = await _add_task(db_session, w, w.sam.employee_id, department_id=uuid.UUID(w.sales))

    answer = await _get(client, w.hr, department_id=w.dispatch, task_id=str(task.id))

    assert answer.status_code == 404


@pytest.mark.asyncio
async def test_a_deadline_soon_changes_the_answer_and_one_without_a_time_zone_is_refused(client, monkeypatch):
    w = await _world(client, monkeypatch, "rt11")
    soon = (datetime.now(UTC) + timedelta(hours=2)).isoformat()

    urgent = await _get(client, w.hr, department_id=w.dispatch, due_at=soon)
    no_zone = await _get(client, w.hr, department_id=w.dispatch, due_at="2099-01-01T10:00:00")

    assert urgent.status_code == 200, urgent.text
    assert urgent.json()["suggestions"][0]["reasons"][0] in ("Clocked in", "Not clocked in, and the task is due soon")
    assert no_zone.status_code == 422


@pytest.mark.asyncio
async def test_without_a_deadline_sent_the_tasks_own_deadline_is_used(client, monkeypatch, db_session):
    w = await _world(client, monkeypatch, "rt12")
    task = await _add_task(db_session, w, w.chidi.employee_id, due_at=datetime.now(UTC) + timedelta(hours=2))

    answer = await _get(client, w.hr, department_id=w.dispatch, task_id=str(task.id))

    assert answer.status_code == 200, answer.text
    assert "Not clocked in, and the task is due soon" in answer.json()["suggestions"][0]["reasons"]


@pytest.mark.asyncio
async def test_a_real_kpi_and_a_real_step_are_accepted(client, monkeypatch, db_session):
    w = await _world(client, monkeypatch, "rt10")
    kpi = await _make_kpi(client, w, "On-time deliveries")
    await _add_task(db_session, w, w.chidi.employee_id, kpi_id=kpi, **_finished(20, 21))
    template = await _create(client, w.hr, "Client Onboarding", w.dispatch)
    step = (await _add(client, w.hr, template["id"], "Dispatch the goods", w.dispatch)).json()["id"]

    by_kpi = await _get(client, w.hr, department_id=w.dispatch, kpi_id=str(kpi))
    by_step = await _get(client, w.hr, department_id=w.dispatch, workflow_step_id=step)

    assert by_kpi.status_code == 200, by_kpi.text
    assert by_step.status_code == 200, by_step.text
    assert "Finished 1 task like this in the last 90 days (too few to judge punctuality)" in by_kpi.json()["suggestions"][0]["reasons"]
