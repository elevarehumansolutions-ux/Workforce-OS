"""Who may ask for suggestions: the people who hand work out in that department.

The same rule as choosing a task's owner (tasks/service.py): HR, the department's own head, or a member with the
manager role who works in that department. Everyone else gets a 403.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import PermissionDeniedException
from app.modules.organization.models import Department
from app.modules.organization.repository import EmployeeRepository, PositionRepository
from app.modules.tenancy_identity.enums import MembershipRole
from app.modules.tenancy_identity.models import Membership


async def refuse_unless_may_hand_out(db: AsyncSession, caller: Membership, department: Department) -> None:
    """Raise PermissionDeniedException unless the caller hands out work in this department."""
    if caller.role == MembershipRole.HR_ADMINISTRATOR.value:
        return

    # Anyone else needs an employee record, to know which department they head or work in.
    employee = await EmployeeRepository(db).get_employee_by_user_id(caller.user_id)
    if employee is not None:
        if department.head_employee_id == employee.id:
            return
        if caller.role == MembershipRole.MANAGER.value:
            position = await PositionRepository(db).get_position_by_id(employee.position_id)
            if position is not None and position.department_id == department.id:
                return

    raise PermissionDeniedException("Only HR, the department's head or its manager can ask who to give a task to")
