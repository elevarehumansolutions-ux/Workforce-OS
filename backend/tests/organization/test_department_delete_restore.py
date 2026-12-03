"""Deleting a department with things still attached is refused; a deleted one can be restored (Undo)."""
import pytest

from tests.conftest import register_verified_and_login
from tests.tasks.test_tasks_router import AUDIT, DEPARTMENTS, TASKS, _world
from tests.workflow.test_step_add import _add
from tests.workflow.test_template_list import _create


async def _hr(client, email: str) -> dict:
    owner = await register_verified_and_login(client, email=email)
    return {"Authorization": f"Bearer {owner['access_token']}"}


async def _new(client, headers, name: str, **fields) -> str:
    answer = await client.post(DEPARTMENTS, json={"name": name, **fields}, headers=headers)
    assert answer.status_code == 200, answer.text
    return answer.json()["id"]


@pytest.mark.asyncio
async def test_an_open_task_blocks_delete_and_a_cancelled_one_does_not(client):
    h = await _hr(client, "dr1@example.com")
    legal = await _new(client, h, "Legal")
    task = (await client.post(TASKS, json={"department_id": legal, "title": "Contract"}, headers=h)).json()

    blocked = await client.delete(f"{DEPARTMENTS}/{legal}", headers=h)
    await client.post(f"{TASKS}/{task['id']}/cancel", json={"reason": "Not needed"}, headers=h)
    allowed = await client.delete(f"{DEPARTMENTS}/{legal}", headers=h)

    assert blocked.status_code == 409
    assert blocked.json()["code"] == "RESOURCE_IN_USE"
    assert "1 open task(s)" in blocked.json()["message"]
    assert allowed.status_code == 200, allowed.text


@pytest.mark.asyncio
async def test_a_kpi_blocks_delete(client):
    h = await _hr(client, "dr2@example.com")
    legal = await _new(client, h, "Legal")
    group = {"kpis": [{"name": "Contracts closed", "weight": "100", "target_value": "10", "unit": "count"}]}
    saved = await client.put(f"{DEPARTMENTS}/{legal}/kpis", json=group, headers=h)
    assert saved.status_code == 200, saved.text

    blocked = await client.delete(f"{DEPARTMENTS}/{legal}", headers=h)

    assert blocked.status_code == 409
    assert "1 KPI(s)" in blocked.json()["message"]


@pytest.mark.asyncio
async def test_a_workflow_template_and_its_step_block_delete(client, monkeypatch):
    w = await _world(client, monkeypatch, "dr3")
    legal = await _new(client, w.hr, "Legal")
    template = await _create(client, w.hr, "Client Onboarding", w.dispatch)
    await _add(client, w.hr, template["id"], "Legal check", legal)

    step_blocked = await client.delete(f"{DEPARTMENTS}/{legal}", headers=w.hr)

    assert step_blocked.status_code == 409
    assert "1 step(s) in workflow templates" in step_blocked.json()["message"]


@pytest.mark.asyncio
async def test_a_deleted_department_comes_back_the_same_and_is_in_the_audit_log(client, monkeypatch):
    w = await _world(client, monkeypatch, "dr4")
    legal = await _new(client, w.hr, "Legal", is_critical=False, revenue_allocation_percentage="12.50")
    await client.delete(f"{DEPARTMENTS}/{legal}", headers=w.hr)

    restored = await client.post(f"{DEPARTMENTS}/{legal}/restore", headers=w.hr)
    log = (await client.get(AUDIT, headers=w.hr)).json()["data"]

    assert restored.status_code == 200, restored.text
    assert restored.json()["id"] == legal
    assert restored.json()["revenue_allocation_percentage"] == "12.50"
    assert (await client.get(f"{DEPARTMENTS}/{legal}", headers=w.hr)).status_code == 200
    assert any(row["action"] == "reinstate" and row["entity_type"] == "department" for row in log)


@pytest.mark.asyncio
async def test_restore_is_refused_when_the_name_was_taken(client):
    h = await _hr(client, "dr5@example.com")
    old = await _new(client, h, "Legal")
    await client.delete(f"{DEPARTMENTS}/{old}", headers=h)
    await _new(client, h, "legal")

    answer = await client.post(f"{DEPARTMENTS}/{old}/restore", headers=h)

    assert answer.status_code == 409, answer.text
    assert answer.json()["code"] == "ALREADY_EXISTS"
    assert "Legal" in answer.json()["message"]


@pytest.mark.asyncio
async def test_only_hr_restores_and_only_a_deleted_department_of_their_own(client, monkeypatch):
    mine = await _world(client, monkeypatch, "dr6")
    other = await _world(client, monkeypatch, "dr6b")
    legal = await _new(client, mine.hr, "Legal")

    still_live = await client.post(f"{DEPARTMENTS}/{legal}/restore", headers=mine.hr)
    await client.delete(f"{DEPARTMENTS}/{legal}", headers=mine.hr)
    not_hr = await client.post(f"{DEPARTMENTS}/{legal}/restore", headers=mine.dana.h)
    other_company = await client.post(f"{DEPARTMENTS}/{legal}/restore", headers=other.hr)

    assert still_live.status_code == 404
    assert not_hr.status_code == 403
    assert other_company.status_code == 404
