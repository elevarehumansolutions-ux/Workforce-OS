"""Confirm-delete of a workflow, a step, an objective and a key result."""
import pytest

from tests.tasks.test_tasks_router import KPIS, _world
from tests.workflow.test_instance_start import INSTANCES, _start, _tasks_of, _template

WORKFLOW = "/api/v1/removal/workflow-templates"
STEP = "/api/v1/removal/workflow-steps"
OBJECTIVE = "/api/v1/removal/objectives"
KEY_RESULT = "/api/v1/removal/key-results"
OKRS = "/api/v1/okrs"


async def _running_case(client, monkeypatch, tag):
    """A two-step workflow with the case "Zenith Ltd" waiting on step 1."""
    w = await _world(client, monkeypatch, tag)
    template = await _template(client, w, ("Pack", w.dispatch, {}), ("Check", w.sales, {}))
    w.template = template["id"]
    steps = (await client.get(f"/api/v1/workflow-templates/{w.template}/steps", headers=w.hr)).json()
    w.first_step = steps[0]["id"]
    w.case = (await _start(client, w.hr, w.template)).json()["id"]
    return w


async def _goal_with_kpi(client, monkeypatch, tag):
    """An objective with one key result, measured by the KPI "On time"."""
    w = await _world(client, monkeypatch, tag)
    w.okr = (await client.post(OKRS, json={"title": "Deliver faster"}, headers=w.hr)).json()["id"]
    w.key_result = (await client.post(
        f"{OKRS}/{w.okr}/key-results", json={"description": "95% on time", "target_value": 95}, headers=w.hr
    )).json()["id"]
    kpi = await client.post(
        KPIS,
        json={"department_id": w.dispatch, "name": "On time", "weight": 100, "key_result_id": w.key_result},
        headers=w.hr,
    )
    w.kpi = kpi.json()["id"]
    return w


@pytest.mark.asyncio
async def test_deleting_a_workflow_cancels_its_running_case(client, monkeypatch):
    w = await _running_case(client, monkeypatch, "rw1")

    listed = (await client.get(f"{WORKFLOW}/{w.template}", headers=w.hr)).json()
    assert listed["running_cases"] == ["Zenith Ltd"] and listed["open_tasks"] == ["Pack: Zenith Ltd"]

    answer = await client.post(f"{WORKFLOW}/{w.template}", headers=w.hr)

    assert answer.status_code == 204, answer.text
    case = (await client.get(f"{INSTANCES}/{w.case}", headers=w.hr)).json()
    assert case["status"] == "cancelled" and "Client Onboarding" in case["cancel_reason"]
    assert [task["status"] for task in await _tasks_of(client, w, w.case)] == ["cancelled"]
    assert (await client.get(f"/api/v1/workflow-templates/{w.template}", headers=w.hr)).status_code == 404


@pytest.mark.asyncio
async def test_deleting_a_step_cancels_its_task_and_moves_the_case_on(client, monkeypatch):
    w = await _running_case(client, monkeypatch, "rw2")

    answer = await client.post(f"{STEP}/{w.first_step}", headers=w.hr)

    assert answer.status_code == 204, answer.text
    tasks = {task["title"]: task["status"] for task in await _tasks_of(client, w, w.case)}
    assert tasks == {"Pack: Zenith Ltd": "cancelled", "Check: Zenith Ltd": "open"}
    steps = (await client.get(f"/api/v1/workflow-templates/{w.template}/steps", headers=w.hr)).json()
    assert [step["name"] for step in steps] == ["Check"]


@pytest.mark.asyncio
async def test_only_hr_may_use_them(client, monkeypatch):
    w = await _running_case(client, monkeypatch, "rw3")

    answer = await client.post(f"{WORKFLOW}/{w.template}", headers=w.dana.h)

    assert answer.status_code == 403


@pytest.mark.asyncio
async def test_deleting_an_objective_keeps_the_kpi_and_unlinks_it(client, monkeypatch):
    w = await _goal_with_kpi(client, monkeypatch, "rg1")

    listed = (await client.get(f"{OBJECTIVE}/{w.okr}", headers=w.hr)).json()
    assert listed == {"key_results": ["95% on time"], "kpis": ["On time"]}

    answer = await client.post(f"{OBJECTIVE}/{w.okr}", headers=w.hr)

    assert answer.status_code == 204, answer.text
    assert (await client.get(f"{OKRS}/{w.okr}", headers=w.hr)).status_code == 404
    assert (await client.get(f"{KPIS}/{w.kpi}", headers=w.hr)).json()["key_result_id"] is None


@pytest.mark.asyncio
async def test_deleting_a_key_result_keeps_the_kpi_and_unlinks_it(client, monkeypatch):
    w = await _goal_with_kpi(client, monkeypatch, "rg2")

    answer = await client.post(f"{KEY_RESULT}/{w.key_result}", headers=w.hr)

    assert answer.status_code == 204, answer.text
    assert (await client.get(f"{KPIS}/{w.kpi}", headers=w.hr)).json()["key_result_id"] is None
    assert (await client.get(f"{OKRS}/{w.okr}", headers=w.hr)).status_code == 200
