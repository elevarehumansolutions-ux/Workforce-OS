"""Routes for confirm-delete. All are for HR administrators only."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, require_org_role
from app.modules.tenancy_identity.models import Membership

from .schemas import (
    DepartmentAttachments,
    DepartmentRemovalRequest,
    GoalAttachments,
    RoleAttachments,
    RoleRemovalRequest,
    StepAttachments,
    WorkflowAttachments,
)
from .service import RemovalService

router = APIRouter()

_HR_ONLY = "hr_administrator"


@router.get("/removal/departments/{department_id}", status_code=200)
async def describe_department(
    department_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    caller: Membership = Depends(require_org_role(_HR_ONLY)),
) -> DepartmentAttachments:
    """What is attached to a department, by name. Raises 404 if unknown."""
    return await RemovalService(db).describe_department(department_id)


@router.post("/removal/departments/{department_id}", status_code=204)
async def remove_department(
    department_id: uuid.UUID,
    data: DepartmentRemovalRequest,
    db: AsyncSession = Depends(get_db),
    caller: Membership = Depends(require_org_role(_HR_ONLY)),
) -> None:
    """Confirmed delete of a department. Raises 404 if unknown, 422 if a destination is missing or wrong."""
    await RemovalService(db).remove_department(caller, department_id, data)
    await db.commit()


@router.get("/removal/positions/{position_id}", status_code=200)
async def describe_role(
    position_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    caller: Membership = Depends(require_org_role(_HR_ONLY)),
) -> RoleAttachments:
    """What is attached to a role, by name. Raises 404 if unknown."""
    return await RemovalService(db).describe_role(position_id)


@router.post("/removal/positions/{position_id}", status_code=204)
async def remove_role(
    position_id: uuid.UUID,
    data: RoleRemovalRequest,
    db: AsyncSession = Depends(get_db),
    caller: Membership = Depends(require_org_role(_HR_ONLY)),
) -> None:
    """Confirmed delete of a role. Raises 404 if unknown, 422 if a destination is missing or wrong."""
    await RemovalService(db).remove_role(caller, position_id, data)
    await db.commit()


@router.get("/removal/workflow-templates/{template_id}", status_code=200)
async def describe_workflow(
    template_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    caller: Membership = Depends(require_org_role(_HR_ONLY)),
) -> WorkflowAttachments:
    """What deleting a workflow would stop. Raises 404 if unknown."""
    return await RemovalService(db).describe_workflow(caller, template_id)


@router.post("/removal/workflow-templates/{template_id}", status_code=204)
async def remove_workflow(
    template_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    caller: Membership = Depends(require_org_role(_HR_ONLY)),
) -> None:
    """Confirmed delete of a workflow and its running cases. Raises 404 if unknown."""
    await RemovalService(db).remove_workflow(caller, template_id)
    await db.commit()


@router.get("/removal/workflow-steps/{step_id}", status_code=200)
async def describe_step(
    step_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    caller: Membership = Depends(require_org_role(_HR_ONLY)),
) -> StepAttachments:
    """What deleting a step would cancel. Raises 404 if unknown."""
    return await RemovalService(db).describe_step(caller, step_id)


@router.post("/removal/workflow-steps/{step_id}", status_code=204)
async def remove_step(
    step_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    caller: Membership = Depends(require_org_role(_HR_ONLY)),
) -> None:
    """Confirmed delete of a step; open tasks on it are cancelled. Raises 404 if unknown."""
    await RemovalService(db).remove_step(caller, step_id)
    await db.commit()


@router.get("/removal/objectives/{okr_id}", status_code=200)
async def describe_objective(
    okr_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    caller: Membership = Depends(require_org_role(_HR_ONLY)),
) -> GoalAttachments:
    """What hangs on an objective. Raises 404 if unknown."""
    return await RemovalService(db).describe_objective(okr_id)


@router.post("/removal/objectives/{okr_id}", status_code=204)
async def remove_objective(
    okr_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    caller: Membership = Depends(require_org_role(_HR_ONLY)),
) -> None:
    """Confirmed delete of an objective; its KPIs are unlinked. Raises 404 if unknown."""
    await RemovalService(db).remove_objective(caller.user_id, okr_id)
    await db.commit()


@router.get("/removal/key-results/{key_result_id}", status_code=200)
async def describe_key_result(
    key_result_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    caller: Membership = Depends(require_org_role(_HR_ONLY)),
) -> GoalAttachments:
    """What hangs on a key result. Raises 404 if unknown."""
    return await RemovalService(db).describe_key_result(key_result_id)


@router.post("/removal/key-results/{key_result_id}", status_code=204)
async def remove_key_result(
    key_result_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    caller: Membership = Depends(require_org_role(_HR_ONLY)),
) -> None:
    """Confirmed delete of a key result; its KPIs are unlinked. Raises 404 if unknown."""
    await RemovalService(db).remove_key_result(caller.user_id, key_result_id)
    await db.commit()
