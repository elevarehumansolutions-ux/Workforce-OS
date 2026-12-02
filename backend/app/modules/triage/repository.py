"""Reads the facts the suggestion ranking needs. ``TriageRepository`` is read-only: it never inserts, updates or
deletes. The only write in the module is ``TriageChoiceRepository`` at the bottom (the manager's answer).

It reads other modules' tables directly (the scoring module does the same), so no finished module had to change.
Every query runs in the caller's RLS-scoped session, so another company's rows are never returned.
"""

import uuid
from datetime import datetime

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.attendance.models import AttendanceRecord
from app.modules.organization.enums import EmployeeStatus
from app.modules.organization.models import Department, Employee, Position
from app.modules.tasks.enums import OPEN_STATUSES, TaskStatus
from app.modules.tasks.models import Task
from app.modules.tasks.overdue import overdue_clause
from app.modules.tenancy_identity.models import Membership

from .models import TriageChoice


class TriageRepository:
    """Collects people and their recent work for the suggestion."""

    def __init__(self, db: AsyncSession):
        """Initialize the repository with an RLS-scoped async session."""
        self._db = db

    async def list_eligible_people(
        self, department_id: uuid.UUID, leave_out_employee_id: uuid.UUID | None
    ) -> list[tuple[Employee, str]]:
        """The people who may be suggested for a task of this department, with their role's title.

        The hard rules, before any ranking: an active employee, not deleted, whose role is in this department,
        and who has a login that is still active (otherwise they could not see or do the task).
        ``leave_out_employee_id`` is the task's current owner, when the task already has one.
        """
        has_active_login = exists().where(
            Membership.user_id == Employee.user_id,
            Membership.organization_id == Employee.organization_id,
            Membership.deactivated_at.is_(None),
        )
        stmt = (
            select(Employee, Position.title)
            .join(Position, Position.id == Employee.position_id)
            .where(
                Position.department_id == department_id,
                Position.deleted_at.is_(None),
                Employee.deleted_at.is_(None),
                Employee.status == EmployeeStatus.ACTIVE,
                Employee.user_id.is_not(None),
                has_active_login,
            )
            .order_by(Employee.first_name, Employee.last_name)
        )
        if leave_out_employee_id is not None:
            stmt = stmt.where(Employee.id != leave_out_employee_id)
        result = await self._db.execute(stmt)
        return [(row[0], row[1]) for row in result.all()]

    async def get_department_head_id(self, department_id: uuid.UUID) -> uuid.UUID | None:
        """The employee who heads the department, or None when it has no head (or no such department)."""
        stmt = select(Department.head_employee_id).where(Department.id == department_id)
        return (await self._db.execute(stmt)).scalar_one_or_none()

    async def get_clock_in_times(self, employee_ids: list[uuid.UUID]) -> dict[uuid.UUID, datetime]:
        """When each of these people clocked in, for those who are clocked in right now.

        "Clocked in" is an attendance record with no clock-out. Anyone not in the answer is not clocked in.
        """
        stmt = select(AttendanceRecord.employee_id, AttendanceRecord.clock_in_at).where(
            AttendanceRecord.employee_id.in_(employee_ids),
            AttendanceRecord.clock_out_at.is_(None),
        )
        result = await self._db.execute(stmt)
        return {row[0]: row[1] for row in result.all()}

    async def get_open_task_counts(
        self, employee_ids: list[uuid.UUID], now: datetime
    ) -> dict[uuid.UUID, tuple[int, int]]:
        """For each person: how many open tasks they hold, and how many of those are overdue.

        Overdue uses the app's own rule (``overdue_clause``): a blocked task is never overdue, and approved
        blocked time moves the real deadline. People with no open tasks are left out of the answer.
        """
        open_stmt = (
            select(Task.assigned_to_employee_id, func.count())
            .where(Task.assigned_to_employee_id.in_(employee_ids), Task.status.in_(OPEN_STATUSES))
            .group_by(Task.assigned_to_employee_id)
        )
        overdue_stmt = (
            select(Task.assigned_to_employee_id, func.count())
            .where(
                Task.assigned_to_employee_id.in_(employee_ids),
                Task.status.in_(OPEN_STATUSES),
                overdue_clause(now),
            )
            .group_by(Task.assigned_to_employee_id)
        )
        open_counts = {row[0]: row[1] for row in (await self._db.execute(open_stmt)).all()}
        overdue_counts = {row[0]: row[1] for row in (await self._db.execute(overdue_stmt)).all()}

        counts = {}
        for employee_id, open_count in open_counts.items():
            counts[employee_id] = (open_count, overdue_counts.get(employee_id, 0))
        return counts

    async def get_similar_task_counts(
        self,
        employee_ids: list[uuid.UUID],
        kpi_id: uuid.UUID | None,
        workflow_step_id: uuid.UUID | None,
        since: datetime,
    ) -> dict[uuid.UUID, tuple[int, int]]:
        """For each person: tasks they finished since ``since`` with the same KPI (else the same workflow step),
        and how many of those were finished on time.

        "Similar" means the same KPI, or, when the task has no KPI, the same workflow step. With neither, nothing
        can be compared and the answer is empty. A task with no deadline cannot be judged, so it is left out.
        On time means finished by the real deadline: the written one plus the blocked time a reviewer approved.
        """
        if kpi_id is not None:
            same_work = Task.kpi_id == kpi_id
        elif workflow_step_id is not None:
            same_work = Task.workflow_step_id == workflow_step_id
        else:
            return {}

        real_deadline = Task.due_at + func.make_interval(0, 0, 0, 0, 0, 0, Task.approved_blocked_seconds)
        finished_stmt = (
            select(Task.assigned_to_employee_id, func.count())
            .where(
                Task.assigned_to_employee_id.in_(employee_ids),
                Task.status == TaskStatus.COMPLETED.value,
                Task.completed_at >= since,
                Task.due_at.is_not(None),
                same_work,
            )
            .group_by(Task.assigned_to_employee_id)
        )
        on_time_stmt = finished_stmt.where(Task.completed_at <= real_deadline)

        finished_counts = {row[0]: row[1] for row in (await self._db.execute(finished_stmt)).all()}
        on_time_counts = {row[0]: row[1] for row in (await self._db.execute(on_time_stmt)).all()}

        counts = {}
        for employee_id, finished in finished_counts.items():
            counts[employee_id] = (finished, on_time_counts.get(employee_id, 0))
        return counts

    async def get_last_task_dates(self, employee_ids: list[uuid.UUID]) -> dict[uuid.UUID, datetime]:
        """When the newest task they hold was created, for each person who has ever held one.

        A task handed over later by a reassignment keeps its first creation date, so it does not count as
        "just given" (a known limit, written in docs/18_SUGGESTED_OWNERS_DESIGN.md). Anyone never given a task
        is left out of the answer.
        """
        stmt = (
            select(Task.assigned_to_employee_id, func.max(Task.created_at))
            .where(Task.assigned_to_employee_id.in_(employee_ids))
            .group_by(Task.assigned_to_employee_id)
        )
        result = await self._db.execute(stmt)
        return {row[0]: row[1] for row in result.all()}


class TriageChoiceRepository:
    """Saves which suggestion a manager took. Only flushes: the router owns the commit."""

    def __init__(self, db: AsyncSession):
        """Initialize the repository with an RLS-scoped async session."""
        self._db = db

    async def create_choice(self, choice: dict) -> TriageChoice:
        """Insert one row and return it."""
        row = TriageChoice(**choice)
        self._db.add(row)
        await self._db.flush()
        return row
