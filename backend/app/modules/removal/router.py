"""Routes for confirm-delete. All are for HR administrators only."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, require_org_role
from app.modules.tenancy_identity.models import Membership

from .schemas import DepartmentAttachments, DepartmentRemovalRequest, RoleAttachments, RoleRemovalRequest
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
