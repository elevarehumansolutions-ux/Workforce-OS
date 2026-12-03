"""FastAPI routes for the Triage module. Nothing here changes a task. The only thing saved is the manager's answer."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_membership, get_db
from app.modules.tenancy_identity.models import Membership

from .schemas import ChoiceRequest, ChoiceResponse, SuggestionsResponse
from .service import TriageService

router = APIRouter()


@router.get("/triage/suggestions", status_code=200)
async def get_suggestions(
    department_id: uuid.UUID = Query(..., description="The department that will do the task"),
    kpi_id: uuid.UUID | None = Query(None, description="The KPI the task counts toward, if any"),
    workflow_step_id: uuid.UUID | None = Query(None, description="The workflow step the task comes from, if any"),
    task_id: uuid.UUID | None = Query(None, description="An existing task: its current owner is left out"),
    due_at: AwareDatetime | None = Query(None, description="The task's deadline, with its time zone"),
    db: AsyncSession = Depends(get_db),
    caller: Membership = Depends(get_current_membership),
) -> SuggestionsResponse:
    """Up to three people best placed to take a task, with the reasons in words.

    For HR, the department's head, and a manager of that department. The manager still chooses: nothing is
    assigned here. With neither a KPI nor a workflow step, past experience cannot be compared and a note says so.

    Raises:
        PermissionDeniedException: 403, the caller does not hand out work in that department.
        DepartmentNotFoundException, KPINotFoundException, WorkflowStepNotFoundException, TaskNotFoundException:
            404, including for ids from another company.
    """
    return await TriageService(db).ask(
        caller, department_id, kpi_id, workflow_step_id, task_id, datetime.now(UTC), due_at
    )


@router.post("/triage/choices", status_code=200)
async def record_choice(
    data: ChoiceRequest,
    db: AsyncSession = Depends(get_db),
    caller: Membership = Depends(get_current_membership),
) -> ChoiceResponse:
    """Record which suggestion the manager took, right after the task was assigned.

    This is how the ranking is judged later: do managers take the first name, or someone else? It never fails
    the assignment: the screen calls it after the assign has succeeded and ignores an error from here.

    Raises:
        PermissionDeniedException: 403, the caller does not hand out work in the task's department.
        TaskNotFoundException: 404, no such task in this company.
        ValidationException: 422, the task is not assigned to that person, or more than three were shown.
    """
    rank = await TriageService(db).record_choice(caller, data.task_id, data.shown, data.chosen_employee_id)
    # The answer is a plain number, built before the commit (afterwards the tenant context is gone).
    response = ChoiceResponse(rank_of_chosen=rank)
    await db.commit()
    return response
