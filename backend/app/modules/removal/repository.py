"""Read-only lists of what is attached to a department or a role. Row security limits every query to one company."""

import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.ai.enums import SuggestionStatus
from app.modules.ai.models import AISuggestion
from app.modules.kpis.models import KPI
from app.modules.organization.models import Employee, Position
from app.modules.tasks.enums import TaskStatus
from app.modules.tasks.models import Task
from app.modules.workflow.enums import InstanceStatus
from app.modules.workflow.models import WorkflowInstance, WorkflowStep, WorkflowStepParticipant, WorkflowTemplate

OPEN_TASK_STATUSES = [TaskStatus.OPEN.value, TaskStatus.IN_PROGRESS.value]


class RemovalRepository:
    """Finds what points at the thing being deleted."""

    def __init__(self, db: AsyncSession):
        """Initialize with an RLS-scoped async session."""
        self._db = db

    async def _all(self, query) -> list:
        return list((await self._db.execute(query)).scalars().all())

    async def list_roles(self, department_id: uuid.UUID) -> list[Position]:
        return await self._all(
            select(Position)
            .where(Position.department_id == department_id, Position.deleted_at.is_(None))
            .order_by(Position.title)
        )

    async def list_people_in_role(self, position_id: uuid.UUID) -> list[Employee]:
        """Everyone still on this role, offboarded people included: they need a role too."""
        return await self._all(
            select(Employee)
            .where(Employee.position_id == position_id, Employee.deleted_at.is_(None))
            .order_by(Employee.first_name, Employee.last_name)
        )

    async def list_roles_reporting_to(self, position_id: uuid.UUID) -> list[Position]:
        return await self._all(
            select(Position)
            .where(Position.reports_to_position_id == position_id, Position.deleted_at.is_(None))
            .order_by(Position.title)
        )

    async def list_open_tasks(self, department_id: uuid.UUID) -> list[Task]:
        """Open standalone tasks. Tasks of a running case are dealt with by cancelling the case."""
        return await self._all(
            select(Task)
            .where(
                Task.department_id == department_id,
                Task.status.in_(OPEN_TASK_STATUSES),
                Task.workflow_instance_id.is_(None),
                Task.deleted_at.is_(None),
            )
            .order_by(Task.created_at)
        )

    async def list_kpis(self, department_id: uuid.UUID) -> list[KPI]:
        return await self._all(
            select(KPI).where(KPI.department_id == department_id, KPI.deleted_at.is_(None)).order_by(KPI.name)
        )

    async def list_templates_using(self, department_id: uuid.UUID) -> list[WorkflowTemplate]:
        """Templates the department owns, or that have a step it does (alone or together with others)."""
        steps_it_joins = select(WorkflowStepParticipant.workflow_step_id).where(
            WorkflowStepParticipant.department_id == department_id
        )
        templates_with_its_steps = select(WorkflowStep.workflow_template_id).where(
            WorkflowStep.deleted_at.is_(None),
            or_(WorkflowStep.department_id == department_id, WorkflowStep.id.in_(steps_it_joins)),
        )
        return await self._all(
            select(WorkflowTemplate)
            .where(
                WorkflowTemplate.deleted_at.is_(None),
                or_(
                    WorkflowTemplate.department_id == department_id,
                    WorkflowTemplate.id.in_(templates_with_its_steps),
                ),
            )
            .order_by(WorkflowTemplate.name)
        )

    async def list_running_cases(
        self, department_id: uuid.UUID, template_ids: list[uuid.UUID]
    ) -> list[WorkflowInstance]:
        """Running cases of those templates, plus any with an open task sitting in this department."""
        cases_with_its_tasks = select(Task.workflow_instance_id).where(
            Task.department_id == department_id,
            Task.status.in_(OPEN_TASK_STATUSES),
            Task.workflow_instance_id.is_not(None),
        )
        return await self._all(
            select(WorkflowInstance)
            .where(
                WorkflowInstance.status == InstanceStatus.IN_PROGRESS.value,
                or_(
                    WorkflowInstance.workflow_template_id.in_(template_ids),
                    WorkflowInstance.id.in_(cases_with_its_tasks),
                ),
            )
            .order_by(WorkflowInstance.created_at)
        )

    async def list_running_cases_of_template(self, template_id: uuid.UUID) -> list[WorkflowInstance]:
        return await self._all(
            select(WorkflowInstance)
            .where(
                WorkflowInstance.workflow_template_id == template_id,
                WorkflowInstance.status == InstanceStatus.IN_PROGRESS.value,
            )
            .order_by(WorkflowInstance.created_at)
        )

    async def list_open_tasks_of_cases(self, case_ids: list[uuid.UUID]) -> list[Task]:
        return await self._all(
            select(Task)
            .where(Task.workflow_instance_id.in_(case_ids), Task.status.in_(OPEN_TASK_STATUSES))
            .order_by(Task.created_at)
        )

    async def list_open_tasks_of_step(self, step_id: uuid.UUID) -> list[Task]:
        return await self._all(
            select(Task)
            .where(
                Task.workflow_step_id == step_id,
                Task.status.in_(OPEN_TASK_STATUSES),
                Task.deleted_at.is_(None),
            )
            .order_by(Task.created_at)
        )

    async def list_kpis_measuring(self, key_result_ids: list[uuid.UUID]) -> list[KPI]:
        return await self._all(
            select(KPI).where(KPI.key_result_id.in_(key_result_ids), KPI.deleted_at.is_(None)).order_by(KPI.name)
        )

    async def list_pending_recommendations(
        self, department_id: uuid.UUID | None, position_ids: list[uuid.UUID], kpi_ids: list[uuid.UUID]
    ) -> list[AISuggestion]:
        """Recommendations waiting for review that point at the department, these roles or these KPIs."""
        targets = [AISuggestion.position_id.in_(position_ids), AISuggestion.kpi_id.in_(kpi_ids)]
        if department_id is not None:
            targets.append(AISuggestion.department_id == department_id)
        return await self._all(
            select(AISuggestion).where(AISuggestion.status == SuggestionStatus.PENDING.value, or_(*targets))
        )
