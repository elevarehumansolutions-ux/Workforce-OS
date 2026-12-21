"""Deletes a department or a role together with what is attached to it, after HR has seen the list and confirmed.

This replaces "block, don't cascade" (2026-09-07) for these two when HR confirms; see 08_DECISIONS.md 2026-12-03.
Nothing here commits: the router commits once at the end, so it all happens or none of it does. The final step is
the ordinary delete, which still checks for anything attached: if something was missed, everything is rolled back.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ValidationException, WorkflowStepNotFoundException
from app.modules.ai.service import AISuggestionService
from app.modules.audit_and_notification.enums import NotificationCategory
from app.modules.audit_and_notification.service import AuditService, NotificationService
from app.modules.kpis.repository import KPIRepository
from app.modules.kpis.schemas import KPIGroupUpdateRequest
from app.modules.kpis.service import KPIService
from app.modules.okrs.repository import KeyResultRepository
from app.modules.okrs.service import KeyResultService, OKRService
from app.modules.organization.enums import EmployeeStatus
from app.modules.organization.models import Employee, Position
from app.modules.organization.service import DepartmentService, EmployeeService, PositionService
from app.modules.tasks.service import TaskService
from app.modules.tenancy_identity.models import Membership
from app.modules.workflow.repository import StepRepository
from app.modules.workflow.service import InstanceService, StepService, TemplateService

from .repository import RemovalRepository
from .schemas import (
    DepartmentAttachments,
    DepartmentRemovalRequest,
    GoalAttachments,
    RoleAttachments,
    RoleRemovalRequest,
    StepAttachments,
    WorkflowAttachments,
)


def _full_name(person: Employee) -> str:
    return person.first_name + " " + person.last_name


class RemovalService:
    """Lists what is attached, and carries out a confirmed delete. The router lets only HR in."""

    def __init__(self, db: AsyncSession):
        """Initialize with an RLS-scoped async session."""
        self._db = db
        self._repo = RemovalRepository(db)
        self._departments = DepartmentService(db)
        self._positions = PositionService(db)
        self._employees = EmployeeService(db)

    # ------------------------------------------------------------------ departments

    async def describe_department(self, department_id: uuid.UUID) -> DepartmentAttachments:
        """What would be affected, by name. Changes nothing.

        Raises:
            DepartmentNotFoundException: Unknown in this company.
        """
        await self._departments.get_department_by_id(department_id)

        roles_with_people = []
        empty_roles = []
        for role in await self._repo.list_roles(department_id):
            people = await self._repo.list_people_in_role(role.id)
            if people:
                names = ", ".join(_full_name(person) for person in people)
                roles_with_people.append(role.title + " (" + names + ")")
            else:
                empty_roles.append(role.title)

        tasks = await self._repo.list_open_tasks(department_id)
        kpis = await self._repo.list_kpis(department_id)
        templates = await self._repo.list_templates_using(department_id)
        cases = await self._repo.list_running_cases(department_id, [t.id for t in templates])
        roles = await self._repo.list_roles(department_id)
        recommendations = await self._repo.list_pending_recommendations(
            department_id, [role.id for role in roles], [kpi.id for kpi in kpis]
        )
        return DepartmentAttachments(
            roles_with_people=roles_with_people,
            empty_roles=empty_roles,
            open_tasks=[task.title for task in tasks],
            kpis=[kpi.name for kpi in kpis],
            workflow_templates=[t.name for t in templates if t.archived_at is None],
            running_cases=[case.subject for case in cases],
            pending_recommendations=len(recommendations),
        )

    async def remove_department(
        self, caller: Membership, department_id: uuid.UUID, choices: DepartmentRemovalRequest
    ) -> None:
        """Delete the department and deal with everything attached to it.

        Raises:
            DepartmentNotFoundException: The department, or the destination, is unknown in this company.
            ValidationException: A destination is needed and missing, or is the department being deleted.
        """
        department = await self._departments.get_department_by_id(department_id)
        # Read now: later steps refresh these objects.
        reason = "Department deleted: " + department.name

        occupied_ids = []
        empty_ids = []
        for role in await self._repo.list_roles(department_id):
            if await self._repo.list_people_in_role(role.id):
                occupied_ids.append(role.id)
            else:
                empty_ids.append(role.id)
        has_tasks = len(await self._repo.list_open_tasks(department_id)) > 0

        # Every check comes before the first change.
        destination = choices.move_to_department_id
        needs_destination = len(occupied_ids) > 0 or (has_tasks and choices.open_tasks == "move")
        if needs_destination and destination is None:
            raise ValidationException(message="Choose the department that takes over the people and tasks")
        if destination is not None:
            if destination == department_id:
                raise ValidationException(message="Choose a different department from the one being deleted")
            await self._departments.get_department_by_id(destination)

        kpi_ids = [kpi.id for kpi in await self._repo.list_kpis(department_id)]
        await self._dismiss_recommendations(caller, department_id, empty_ids, kpi_ids)
        await self._stop_workflows(caller, department_id, reason)
        await self._deal_with_tasks(caller, department_id, choices, reason, kpi_ids)
        await self._delete_kpis(caller, department_id)
        for role_id in occupied_ids:
            await self._move_role(caller, role_id, destination)
        for role_id in empty_ids:
            await self._delete_empty_role(caller, role_id)

        await self._departments.delete_department(department_id, caller.user_id)

    async def _stop_workflows(self, caller: Membership, department_id: uuid.UUID, reason: str) -> None:
        """Cancel running cases first (that closes their tasks), then archive the templates."""
        templates = await self._repo.list_templates_using(department_id)
        template_ids = [t.id for t in templates]
        to_archive = [t.id for t in templates if t.archived_at is None]
        case_ids = [case.id for case in await self._repo.list_running_cases(department_id, template_ids)]

        for case_id in case_ids:
            await InstanceService(self._db).cancel_instance(caller, case_id, reason)
        for template_id in to_archive:
            await TemplateService(self._db).archive_template(caller, template_id)

    async def _deal_with_tasks(
        self,
        caller: Membership,
        department_id: uuid.UUID,
        choices: DepartmentRemovalRequest,
        reason: str,
        kpi_ids: list[uuid.UUID],
    ) -> None:
        tasks = await self._repo.list_open_tasks(department_id)
        # Collected first: each change refreshes the task objects.
        found = [(task.id, task.kpi_id in kpi_ids) for task in tasks]
        task_service = TaskService(self._db)
        for task_id, kpi_is_going in found:
            if choices.open_tasks == "cancel":
                await task_service.cancel_task(caller, task_id, reason)
            else:
                await task_service.move_to_department(caller, task_id, choices.move_to_department_id, kpi_is_going)

    async def _delete_kpis(self, caller: Membership, department_id: uuid.UUID) -> None:
        """Past scores stay. KPIs are only ever deleted by saving their group (department + location) without them."""
        location_ids = []
        for kpi in await self._repo.list_kpis(department_id):
            if kpi.location_id not in location_ids:
                location_ids.append(kpi.location_id)
        for location_id in location_ids:
            await KPIService(self._db).reconcile_kpis(
                caller.organization_id, caller.user_id, department_id, location_id, KPIGroupUpdateRequest(kpis=[])
            )

    async def _move_role(self, caller: Membership, role_id: uuid.UUID, destination: uuid.UUID) -> None:
        """Move a role and its people to the destination, and tell them."""
        role = await self._positions.move_position(role_id, destination, caller.user_id)
        title = role.title
        people = await self._repo.list_people_in_role(role_id)
        await self._tell_people(caller, people, "Your role moved: " + title, "Its old department was deleted.")

    # ------------------------------------------------------------------ roles

    async def describe_role(self, position_id: uuid.UUID) -> RoleAttachments:
        """What would be affected, by name. Changes nothing.

        Raises:
            PositionNotFoundException: Unknown in this company.
        """
        await self._positions.get_position_by_id(position_id)
        people = await self._repo.list_people_in_role(position_id)
        reports = await self._repo.list_roles_reporting_to(position_id)
        recommendations = await self._repo.list_pending_recommendations(None, [position_id], [])
        return RoleAttachments(
            people=[_full_name(person) for person in people],
            roles_reporting_to_it=[role.title for role in reports],
            pending_recommendations=len(recommendations),
        )

    async def remove_role(self, caller: Membership, position_id: uuid.UUID, choices: RoleRemovalRequest) -> None:
        """Move its people to the chosen role, hand its reports to its boss, and delete it.

        Raises:
            PositionNotFoundException: The role, or the destination, is unknown in this company.
            ValidationException: A destination is needed and missing, or is the role being deleted.
        """
        await self._positions.get_position_by_id(position_id)
        people = await self._repo.list_people_in_role(position_id)
        destination = choices.move_people_to_position_id
        if people and destination is None:
            raise ValidationException(message="Choose the role these people move to")
        if destination is not None:
            if destination == position_id:
                raise ValidationException(message="Choose a different role from the one being deleted")
            await self._positions.get_position_by_id(destination)

        await self._dismiss_recommendations(caller, None, [position_id], [])
        # (id, user, is active) read first: moving refreshes the objects.
        found = [(person.id, person.status == EmployeeStatus.ACTIVE) for person in people]
        for employee_id, is_active in found:
            if is_active:
                await self._employees.move_employee(employee_id, destination, caller.user_id)
            else:
                # An offboarded person can't be "moved", but their record still needs a role that exists.
                await self._employees.update_employee(employee_id, caller.user_id, {"position_id": destination})
        if people:
            new_role: Position = await self._positions.get_position_by_id(destination)
            moved = await self._repo.list_people_in_role(destination)
            moved_ids = [employee_id for employee_id, _is_active in found]
            await self._tell_people(
                caller,
                [person for person in moved if person.id in moved_ids],
                "Your role changed to " + new_role.title,
                "Your old role was deleted.",
            )
        await self._delete_empty_role(caller, position_id)

    # ------------------------------------------------------------------ workflows

    async def describe_workflow(self, caller: Membership, template_id: uuid.UUID) -> WorkflowAttachments:
        """What deleting a workflow would stop. Changes nothing.

        Raises:
            WorkflowTemplateNotFoundException: Unknown in this company.
        """
        await TemplateService(self._db).get_template(caller, template_id)
        cases = await self._repo.list_running_cases_of_template(template_id)
        tasks = await self._repo.list_open_tasks_of_cases([case.id for case in cases])
        return WorkflowAttachments(
            running_cases=[case.subject for case in cases],
            open_tasks=[task.title for task in tasks],
        )

    async def remove_workflow(self, caller: Membership, template_id: uuid.UUID) -> None:
        """Cancel its running cases (that closes their tasks), then delete it.

        Raises:
            WorkflowTemplateNotFoundException: Unknown in this company.
        """
        templates = TemplateService(self._db)
        template = await templates.get_template(caller, template_id)
        # Read now: later steps refresh this object.
        reason = "Workflow deleted: " + template.name

        case_ids = [case.id for case in await self._repo.list_running_cases_of_template(template_id)]
        for case_id in case_ids:
            await InstanceService(self._db).cancel_instance(caller, case_id, reason)
        await templates.delete_template(caller, template_id)

    async def describe_step(self, caller: Membership, step_id: uuid.UUID) -> StepAttachments:
        """What deleting a step would cancel. Changes nothing.

        Raises:
            WorkflowStepNotFoundException: Unknown in this company.
        """
        await self._check_step_exists(step_id)
        tasks = await self._repo.list_open_tasks_of_step(step_id)
        return StepAttachments(open_tasks=[task.title for task in tasks])

    async def remove_step(self, caller: Membership, step_id: uuid.UUID) -> None:
        """Cancel the open tasks on a step, so each case moves on, then delete the step.

        Raises:
            WorkflowStepNotFoundException: Unknown in this company.
        """
        await self._check_step_exists(step_id)
        task_service = TaskService(self._db)

        # One at a time, looking again after each: on a step several departments share, cancelling
        # the lead's task also closes the helpers' tasks.
        tasks = await self._repo.list_open_tasks_of_step(step_id)
        while tasks:
            await task_service.cancel_task(caller, tasks[0].id, "The workflow step was deleted")
            tasks = await self._repo.list_open_tasks_of_step(step_id)

        await StepService(self._db).delete_step(caller, step_id)

    async def _check_step_exists(self, step_id: uuid.UUID) -> None:
        if await StepRepository(self._db).get_step_by_id(step_id) is None:
            raise WorkflowStepNotFoundException()

    # ------------------------------------------------------------------ objectives and key results

    async def describe_objective(self, okr_id: uuid.UUID) -> GoalAttachments:
        """What hangs on an objective. Changes nothing.

        Raises:
            OKRNotFoundException: Unknown in this company.
        """
        await OKRService(self._db).get_okr_by_id(okr_id)
        key_results = await KeyResultRepository(self._db).list_all_key_results_of_okr(okr_id)
        kpis = await self._repo.list_kpis_measuring([kr.id for kr in key_results])
        return GoalAttachments(
            key_results=[kr.description for kr in key_results],
            kpis=[kpi.name for kpi in kpis],
        )

    async def remove_objective(self, actor_user_id: uuid.UUID, okr_id: uuid.UUID) -> None:
        """Unlink the KPIs measuring it, then delete it with its key results.

        Raises:
            OKRNotFoundException: Unknown in this company.
        """
        objectives = OKRService(self._db)
        await objectives.get_okr_by_id(okr_id)
        key_results = await KeyResultRepository(self._db).list_all_key_results_of_okr(okr_id)
        await self._unlink_kpis(actor_user_id, [kr.id for kr in key_results])
        await objectives.delete_okr(okr_id, actor_user_id)

    async def describe_key_result(self, key_result_id: uuid.UUID) -> GoalAttachments:
        """What hangs on a key result. Changes nothing.

        Raises:
            KeyResultNotFoundException: Unknown in this company.
        """
        await KeyResultService(self._db).get_key_result_by_id(key_result_id)
        kpis = await self._repo.list_kpis_measuring([key_result_id])
        return GoalAttachments(key_results=[], kpis=[kpi.name for kpi in kpis])

    async def remove_key_result(self, actor_user_id: uuid.UUID, key_result_id: uuid.UUID) -> None:
        """Unlink the KPIs measuring it, then delete it.

        Raises:
            KeyResultNotFoundException: Unknown in this company.
        """
        key_results = KeyResultService(self._db)
        await key_results.get_key_result_by_id(key_result_id)
        await self._unlink_kpis(actor_user_id, [key_result_id])
        await key_results.delete_key_result(key_result_id, actor_user_id)

    async def _unlink_kpis(self, actor_user_id: uuid.UUID, key_result_ids: list[uuid.UUID]) -> None:
        """The KPIs keep their weights and scores; they just stop pointing at the key result."""
        kpi_repo = KPIRepository(self._db)
        for kpi in await self._repo.list_kpis_measuring(key_result_ids):
            old_key_result_id = str(kpi.key_result_id)  # read before the update changes the object
            await kpi_repo.update_kpi(kpi, {"key_result_id": None})
            await AuditService(self._db).log_action(
                organization_id=kpi.organization_id,
                actor_user_id=actor_user_id,
                action="update",
                entity_type="kpi",
                entity_id=kpi.id,
                changes={"old": {"key_result_id": old_key_result_id}, "new": {"key_result_id": None}},
            )

    # ------------------------------------------------------------------ shared

    async def _delete_empty_role(self, caller: Membership, position_id: uuid.UUID) -> None:
        """Roles that reported to it now report to its boss (or to nobody, if it had none)."""
        role = await self._positions.get_position_by_id(position_id)
        boss_id = role.reports_to_position_id
        report_ids = [report.id for report in await self._repo.list_roles_reporting_to(position_id)]
        for report_id in report_ids:
            await self._positions.update_position(report_id, caller.user_id, {"reports_to_position_id": boss_id})
        await self._positions.delete_position(position_id, caller.user_id)

    async def _dismiss_recommendations(
        self,
        caller: Membership,
        department_id: uuid.UUID | None,
        position_ids: list[uuid.UUID],
        kpi_ids: list[uuid.UUID],
    ) -> None:
        found = await self._repo.list_pending_recommendations(department_id, position_ids, kpi_ids)
        for suggestion_id in [suggestion.id for suggestion in found]:
            await AISuggestionService(self._db).reject_suggestion(suggestion_id, caller.user_id)

    async def _tell_people(self, caller: Membership, people: list[Employee], title: str, body: str) -> None:
        """An in-app notice to each person with a login, except the one doing the deleting."""
        user_ids = [p.user_id for p in people if p.user_id is not None and p.user_id != caller.user_id]
        if user_ids:
            await NotificationService(self._db).notify(
                organization_id=caller.organization_id,
                recipient_user_ids=user_ids,
                category=NotificationCategory.SYSTEM,
                title=title,
                body=body,
            )
