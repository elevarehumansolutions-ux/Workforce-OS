"""A deleted company's saved suggestion choices are erased with it, in the right order (they point at tasks)."""
import uuid

import pytest
from sqlalchemy import text

from app.modules.auth.purge import PURGE_AFTER_DAYS, purge_company
from app.modules.tasks.models import Task
from app.modules.triage.models import TriageChoice
from tests.conftest import set_org_context
from tests.memberships.test_purge_company import _age, _count, _delete_zenith, _two_companies_with_people


@pytest.mark.asyncio
async def test_choices_are_erased_with_the_company_and_do_not_block_the_purge(client, db_session):
    first, first_department, zenith = await _two_companies_with_people(client, "pg_triage1@example.com")
    zenith_id = zenith["organization"]["id"]
    org = uuid.UUID(zenith_id)

    # A task in Zenith's department held by one of its people, and a saved choice about it.
    await set_org_context(db_session, zenith_id)
    department_id = (await db_session.execute(text("SELECT id FROM departments"))).scalars().first()
    employee_id = (await db_session.execute(text("SELECT id FROM employees"))).scalars().first()
    task = Task(organization_id=org, department_id=department_id, title="A task", status="open",
                assigned_to_employee_id=employee_id)
    db_session.add(task)
    await db_session.flush()
    db_session.add(TriageChoice(
        organization_id=org, task_id=task.id, chosen_by_user_id=uuid.UUID(first["user"]["id"]),
        chosen_employee_id=employee_id, shown_employee_ids=[str(employee_id)], rank_of_chosen=1,
    ))
    await db_session.flush()
    assert await _count(db_session, "triage_choices", zenith_id) == 1

    await _delete_zenith(client, first, zenith)
    await _age(db_session, zenith_id, PURGE_AFTER_DAYS + 1)
    removed = await purge_company(db_session, org)

    assert removed is not None
    assert removed["triage_choices"] == 1 and removed["tasks"] == 1
    assert await _count(db_session, "triage_choices", zenith_id) == 0
    assert await _count(db_session, "tasks", zenith_id) == 0
