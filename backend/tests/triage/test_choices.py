"""POST /triage/choices: recording which suggestion the manager took."""
import uuid

import pytest
from sqlalchemy import select

from app.modules.triage.models import TriageChoice
from tests.conftest import commit_like_production, set_org_context
from tests.tasks.test_tasks_router import _world
from tests.triage.test_repository import _add_task

URL = "/api/v1/triage/choices"


async def _post(client, headers, task, shown, chosen):
    body = {"task_id": str(task.id), "shown": [str(s) for s in shown], "chosen_employee_id": str(chosen)}
    return await client.post(URL, json=body, headers=headers)


async def _rows(db_session, w) -> list[TriageChoice]:
    await set_org_context(db_session, w.owner["organization"]["id"])
    return list((await db_session.execute(select(TriageChoice))).scalars().all())


@pytest.mark.asyncio
async def test_the_first_suggestion_taken_is_rank_1_and_saved(client, monkeypatch, db_session):
    w = await _world(client, monkeypatch, "ch1")
    task = await _add_task(db_session, w, w.chidi.employee_id)
    shown = [w.chidi.employee_id, w.dana.employee_id, w.bola.employee_id]
    commit_like_production(db_session, monkeypatch)

    answer = await _post(client, w.hr, task, shown, w.chidi.employee_id)

    assert answer.status_code == 200, answer.text
    assert answer.json() == {"rank_of_chosen": 1}
    rows = await _rows(db_session, w)
    assert len(rows) == 1
    assert rows[0].task_id == task.id
    assert rows[0].chosen_employee_id == uuid.UUID(w.chidi.employee_id)
    assert rows[0].shown_employee_ids == shown
    assert rows[0].rank_of_chosen == 1
    assert str(rows[0].chosen_by_user_id) == w.owner["user"]["id"]


@pytest.mark.asyncio
async def test_the_third_suggestion_is_rank_3(client, monkeypatch, db_session):
    w = await _world(client, monkeypatch, "ch2")
    task = await _add_task(db_session, w, w.bola.employee_id)
    shown = [w.chidi.employee_id, w.dana.employee_id, w.bola.employee_id]

    answer = await _post(client, w.hr, task, shown, w.bola.employee_id)

    assert answer.json() == {"rank_of_chosen": 3}


@pytest.mark.asyncio
async def test_someone_who_was_not_suggested_has_no_rank(client, monkeypatch, db_session):
    w = await _world(client, monkeypatch, "ch3")
    task = await _add_task(db_session, w, w.tunde.employee_id)
    shown = [w.chidi.employee_id, w.dana.employee_id, w.bola.employee_id]

    answer = await _post(client, w.hr, task, shown, w.tunde.employee_id)

    assert answer.status_code == 200, answer.text
    assert answer.json() == {"rank_of_chosen": None}
    assert (await _rows(db_session, w))[0].rank_of_chosen is None


@pytest.mark.asyncio
async def test_a_choice_with_nothing_shown_is_recorded_as_someone_else(client, monkeypatch, db_session):
    w = await _world(client, monkeypatch, "ch4")
    task = await _add_task(db_session, w, w.chidi.employee_id)

    answer = await _post(client, w.hr, task, [], w.chidi.employee_id)

    assert answer.status_code == 200, answer.text
    assert answer.json() == {"rank_of_chosen": None}


@pytest.mark.asyncio
async def test_nothing_is_recorded_when_the_task_is_not_held_by_that_person(client, monkeypatch, db_session):
    w = await _world(client, monkeypatch, "ch5")
    task = await _add_task(db_session, w, w.chidi.employee_id)

    answer = await _post(client, w.hr, task, [w.bola.employee_id], w.bola.employee_id)

    assert answer.status_code == 422
    assert await _rows(db_session, w) == []


@pytest.mark.asyncio
async def test_more_than_three_shown_is_refused(client, monkeypatch, db_session):
    w = await _world(client, monkeypatch, "ch6")
    task = await _add_task(db_session, w, w.chidi.employee_id)
    shown = [w.chidi.employee_id, w.dana.employee_id, w.bola.employee_id, w.tunde.employee_id]

    answer = await _post(client, w.hr, task, shown, w.chidi.employee_id)

    assert answer.status_code == 422
    assert await _rows(db_session, w) == []


@pytest.mark.asyncio
async def test_head_and_manager_may_record_but_others_may_not(client, monkeypatch, db_session):
    w = await _world(client, monkeypatch, "ch7")
    task = await _add_task(db_session, w, w.chidi.employee_id)
    shown = [w.chidi.employee_id]

    by_head = await _post(client, w.tunde.h, task, shown, w.chidi.employee_id)
    by_manager = await _post(client, w.dana.h, task, shown, w.chidi.employee_id)
    by_employee = await _post(client, w.bola.h, task, shown, w.chidi.employee_id)
    by_other_manager = await _post(client, w.sam.h, task, shown, w.chidi.employee_id)

    assert by_head.status_code == 200 and by_manager.status_code == 200
    assert by_employee.status_code == 403 and by_employee.json()["code"] == "PERMISSION_DENIED"
    assert by_other_manager.status_code == 403
    assert len(await _rows(db_session, w)) == 2


@pytest.mark.asyncio
async def test_unknown_task_and_another_companys_task_are_404(client, monkeypatch, db_session):
    mine = await _world(client, monkeypatch, "ch8")
    other = await _world(client, monkeypatch, "ch8b")
    their_task = await _add_task(db_session, other, other.chidi.employee_id)
    await set_org_context(db_session, mine.owner["organization"]["id"])

    unknown = await client.post(
        URL,
        json={"task_id": str(uuid.uuid4()), "shown": [], "chosen_employee_id": mine.chidi.employee_id},
        headers=mine.hr,
    )
    theirs = await _post(client, mine.hr, their_task, [], other.chidi.employee_id)

    assert unknown.status_code == 404 and unknown.json()["code"] == "TASK_NOT_FOUND"
    assert theirs.status_code == 404


@pytest.mark.asyncio
async def test_a_company_never_sees_another_companys_choices(client, monkeypatch, db_session):
    mine = await _world(client, monkeypatch, "ch9")
    other = await _world(client, monkeypatch, "ch9b")
    task = await _add_task(db_session, other, other.chidi.employee_id)
    recorded = await _post(client, other.hr, task, [other.chidi.employee_id], other.chidi.employee_id)
    assert recorded.status_code == 200, recorded.text

    assert await _rows(db_session, mine) == []
    assert len(await _rows(db_session, other)) == 1
