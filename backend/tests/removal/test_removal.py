"""Confirm-delete of a department or role: the list of what is attached, and what happens to each thing."""
import uuid
from decimal import Decimal

import pytest

from app.modules.ai.schemas import AISuggestionCreateRequest
from app.modules.ai.service import AISuggestionService
from tests.conftest import set_org_context
from tests.tasks.test_tasks_router import (
    DEPARTMENTS,
    EMPLOYEES,
    KPIS,
    NOTIFICATIONS,
    POSITIONS,
    TASKS,
    _task,
    _world,
)
from tests.workflow.test_instance_start import INSTANCES, _start, _template

DEPARTMENT = "/api/v1/removal/departments"
ROLE = "/api/v1/removal/positions"


async def _loaded_dispatch(client, monkeypatch, tag):
    """Dispatch has people, an empty role with a role under it, a KPI, an open task, and a running case."""
    w = await _world(client, monkeypatch, tag)
    w.kpi = (await client.post(KPIS, json={"department_id": w.dispatch, "name": "On time", "weight": 100}, headers=w.hr)).json()["id"]
    w.lead = (await client.post(POSITIONS, json={"department_id": w.dispatch, "title": "Lead"}, headers=w.hr)).json()["id"]
    w.junior = (await client.post(
        POSITIONS, json={"department_id": w.sales, "title": "Junior", "reports_to_position_id": w.lead}, headers=w.hr
    )).json()["id"]
    w.loose = (await _task(client, w.hr, w.dispatch, title="Pack boxes", kpi_id=w.kpi,
                           assigned_to_employee_id=w.chidi.employee_id, due_at="2099-01-01T10:00:00+00:00")).json()["id"]
    w.template = (await _template(client, w, ("Dispatch the goods", w.dispatch, {})))["id"]
    w.case = (await _start(client, w.hr, w.template)).json()["id"]
    return w


async def _get_task(client, w, task_id):
    return (await client.get(f"{TASKS}/{task_id}", headers=w.hr)).json()


@pytest.mark.asyncio
async def test_the_list_names_everything_and_changes_nothing(client, monkeypatch):
    w = await _loaded_dispatch(client, monkeypatch, "rm1")

    answer = await client.get(f"{DEPARTMENT}/{w.dispatch}", headers=w.hr)

    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert len(body["roles_with_people"]) == 1 and "Chidi Tester" in body["roles_with_people"][0]
    assert body["empty_roles"] == ["Lead"]
    assert body["open_tasks"] == ["Pack boxes"]
    assert body["kpis"] == ["On time"]
    assert body["workflow_templates"] == ["Client Onboarding"]
    assert body["running_cases"] == ["Zenith Ltd"]
    assert (await client.get(f"{DEPARTMENTS}/{w.dispatch}", headers=w.hr)).status_code == 200


@pytest.mark.asyncio
async def test_confirming_with_move_keeps_the_people_and_the_loose_task(client, monkeypatch):
    w = await _loaded_dispatch(client, monkeypatch, "rm2")

    answer = await client.post(f"{DEPARTMENT}/{w.dispatch}", json={"move_to_department_id": w.sales}, headers=w.hr)

    assert answer.status_code == 204, answer.text
    assert (await client.get(f"{DEPARTMENTS}/{w.dispatch}", headers=w.hr)).status_code == 404
    task = await _get_task(client, w, w.loose)
    assert task["status"] == "open" and task["department_id"] == w.sales and task["kpi_id"] is None
    assert task["assigned_to_employee_id"] == w.chidi.employee_id
    position = (await client.get(f"{EMPLOYEES}/{w.chidi.employee_id}", headers=w.hr)).json()["position_id"]
    assert (await client.get(f"{POSITIONS}/{position}", headers=w.hr)).json()["department_id"] == w.sales
    assert (await client.get(f"{POSITIONS}/{w.lead}", headers=w.hr)).status_code == 404
    assert (await client.get(f"{POSITIONS}/{w.junior}", headers=w.hr)).json()["reports_to_position_id"] is None
    case = (await client.get(f"{INSTANCES}/{w.case}", headers=w.hr)).json()
    assert case["status"] == "cancelled" and case["cancel_reason"] == "Department deleted: Dispatch"
    assert (await client.get(f"/api/v1/kpis/{w.kpi}", headers=w.hr)).status_code == 404
    titles = [n["title"] for n in (await client.get(NOTIFICATIONS, headers=w.chidi.h)).json()]
    assert "Task moved: Pack boxes" in titles and "Your role moved: Officer" in titles


@pytest.mark.asyncio
async def test_confirming_with_cancel_cancels_the_loose_task(client, monkeypatch):
    w = await _loaded_dispatch(client, monkeypatch, "rm3")

    answer = await client.post(
        f"{DEPARTMENT}/{w.dispatch}", json={"move_to_department_id": w.sales, "open_tasks": "cancel"}, headers=w.hr
    )

    assert answer.status_code == 204, answer.text
    task = await _get_task(client, w, w.loose)
    assert task["status"] == "cancelled" and task["cancel_reason"] == "Department deleted: Dispatch"


@pytest.mark.asyncio
async def test_without_a_usable_destination_nothing_happens(client, monkeypatch):
    w = await _loaded_dispatch(client, monkeypatch, "rm4")

    none = await client.post(f"{DEPARTMENT}/{w.dispatch}", json={}, headers=w.hr)
    itself = await client.post(f"{DEPARTMENT}/{w.dispatch}", json={"move_to_department_id": w.dispatch}, headers=w.hr)
    unknown = await client.post(f"{DEPARTMENT}/{w.dispatch}", json={"move_to_department_id": str(uuid.uuid4())}, headers=w.hr)

    assert none.status_code == 422 and itself.status_code == 422 and unknown.status_code == 404
    assert (await _get_task(client, w, w.loose))["status"] == "open"
    assert (await client.get(f"{INSTANCES}/{w.case}", headers=w.hr)).json()["status"] == "in_progress"


@pytest.mark.asyncio
async def test_a_pending_recommendation_is_dismissed(client, monkeypatch, db_session):
    w = await _world(client, monkeypatch, "rm5")
    empty = (await client.post(DEPARTMENTS, json={"name": "Legal"}, headers=w.hr)).json()["id"]
    org_id = uuid.UUID(w.owner["organization"]["id"])
    await set_org_context(db_session, org_id)
    await AISuggestionService(db_session).create_suggestion_if_eligible(
        org_id,
        AISuggestionCreateRequest(
            suggestion_type="revenue_allocation",
            department_id=uuid.UUID(empty),
            suggested_revenue_allocation_percentage=Decimal("40"),
            rationale="x",
        ),
    )

    listed = await client.get(f"{DEPARTMENT}/{empty}", headers=w.hr)
    answer = await client.post(f"{DEPARTMENT}/{empty}", json={}, headers=w.hr)

    assert listed.json()["pending_recommendations"] == 1
    assert answer.status_code == 204, answer.text


@pytest.mark.asyncio
async def test_only_hr_and_only_their_own_company(client, monkeypatch):
    mine = await _world(client, monkeypatch, "rm6")
    other = await _world(client, monkeypatch, "rm6b")

    manager = await client.get(f"{DEPARTMENT}/{mine.dispatch}", headers=mine.dana.h)
    head = await client.post(f"{DEPARTMENT}/{mine.dispatch}", json={"move_to_department_id": mine.sales}, headers=mine.tunde.h)
    theirs = await client.get(f"{DEPARTMENT}/{mine.dispatch}", headers=other.hr)

    assert manager.status_code == 403 and head.status_code == 403
    assert theirs.status_code == 404


@pytest.mark.asyncio
async def test_deleting_a_role_moves_its_people_and_hands_its_reports_up(client, monkeypatch):
    w = await _world(client, monkeypatch, "rm7")
    sales_role = (await client.get(f"{EMPLOYEES}/{w.sam.employee_id}", headers=w.hr)).json()["position_id"]
    old_role = (await client.get(f"{EMPLOYEES}/{w.chidi.employee_id}", headers=w.hr)).json()["position_id"]
    boss = (await client.post(POSITIONS, json={"department_id": w.dispatch, "title": "Boss"}, headers=w.hr)).json()["id"]
    await client.patch(f"{POSITIONS}/{old_role}", json={"reports_to_position_id": boss}, headers=w.hr)
    under = (await client.post(
        POSITIONS, json={"department_id": w.dispatch, "title": "Under", "reports_to_position_id": old_role}, headers=w.hr
    )).json()["id"]

    # Bola has left, but the record still sits on the role and must move too.
    offboarded = await client.post(f"{EMPLOYEES}/{w.bola.employee_id}/offboard", json={}, headers=w.hr)
    assert offboarded.status_code == 200, offboarded.text

    listed = (await client.get(f"{ROLE}/{old_role}", headers=w.hr)).json()
    missing = await client.post(f"{ROLE}/{old_role}", json={}, headers=w.hr)
    done = await client.post(f"{ROLE}/{old_role}", json={"move_people_to_position_id": sales_role}, headers=w.hr)

    assert "Chidi Tester" in listed["people"] and listed["roles_reporting_to_it"] == ["Under"]
    assert missing.status_code == 422
    assert done.status_code == 204, done.text
    assert (await client.get(f"{EMPLOYEES}/{w.chidi.employee_id}", headers=w.hr)).json()["position_id"] == sales_role
    assert (await client.get(f"{EMPLOYEES}/{w.bola.employee_id}", headers=w.hr)).json()["position_id"] == sales_role
    assert (await client.get(f"{POSITIONS}/{under}", headers=w.hr)).json()["reports_to_position_id"] == boss
    assert (await client.get(f"{POSITIONS}/{old_role}", headers=w.hr)).status_code == 404
    titles = [n["title"] for n in (await client.get(NOTIFICATIONS, headers=w.chidi.h)).json()]
    assert "Your role changed to Rep" in titles
