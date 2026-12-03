"""Suggests who should get a task. Read-only: it never assigns anything, the manager does.

``ask`` is what the router calls: it checks the request and who is asking. ``suggest_owners`` only works out the
suggestion. Suggesting never changes anything; the only thing saved is the manager's answer (``record_choice``).
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    DepartmentNotFoundException,
    KPINotFoundException,
    TaskNotFoundException,
    ValidationException,
    WorkflowStepNotFoundException,
)
from app.modules.kpis.repository import KPIRepository
from app.modules.organization.repository import DepartmentRepository
from app.modules.tasks.repository import TaskRepository
from app.modules.tenancy_identity.models import Membership
from app.modules.workflow.repository import StepRepository

from .access import refuse_unless_may_hand_out
from .reasons import head_is_backup, notes_for, reasons_for
from .repository import TriageChoiceRepository, TriageRepository
from .schemas import SuggestedPerson, SuggestionsResponse
from .scoring import PersonFacts, is_urgent, rank_people
from .weights import EXPERIENCE_DAYS, MAX_SUGGESTIONS


class TriageService:
    """Business logic for the suggested owners."""

    def __init__(self, db: AsyncSession):
        """Initialize the service with an RLS-scoped async session."""
        self._db = db
        self._repo = TriageRepository(db)

    async def ask(
        self,
        caller: Membership,
        department_id: uuid.UUID,
        kpi_id: uuid.UUID | None,
        workflow_step_id: uuid.UUID | None,
        task_id: uuid.UUID | None,
        now: datetime,
        due_at: datetime | None = None,
    ) -> SuggestionsResponse:
        """What the router calls: check the request, then suggest.

        ``due_at`` is the deadline typed on the screen. Without one, an existing task's own deadline is used.

        Order of checks: the department exists, the caller hands out work in it, then the KPI, the workflow step and
        the task (when given) are real and in this company. A task must belong to this department; its current owner
        is left out of the suggestions.

        Raises:
            DepartmentNotFoundException, KPINotFoundException, WorkflowStepNotFoundException, TaskNotFoundException:
                404, also for another company's ids.
            PermissionDeniedException: 403, the caller does not hand out work in this department.
        """
        department = await DepartmentRepository(self._db).get_department_by_id(department_id)
        if department is None:
            raise DepartmentNotFoundException()
        await refuse_unless_may_hand_out(self._db, caller, department)

        if kpi_id is not None and await KPIRepository(self._db).get_kpi_by_id(kpi_id) is None:
            raise KPINotFoundException()
        if workflow_step_id is not None and await StepRepository(self._db).get_step_by_id(workflow_step_id) is None:
            raise WorkflowStepNotFoundException()

        leave_out_employee_id = None
        if task_id is not None:
            task = await TaskRepository(self._db).get_task_by_id(task_id)
            if task is None or task.department_id != department_id:
                raise TaskNotFoundException()
            leave_out_employee_id = task.assigned_to_employee_id
            if due_at is None:
                due_at = task.due_at

        return await self.suggest_owners(department_id, kpi_id, workflow_step_id, leave_out_employee_id, now, due_at)

    async def record_choice(
        self,
        caller: Membership,
        task_id: uuid.UUID,
        shown: list[uuid.UUID],
        chosen_employee_id: uuid.UUID,
    ) -> int | None:
        """Save which suggestion the manager took, and return the chosen person's rank (1 to 3, or None).

        Called by the screen right AFTER it assigned the task. Only recorded when the task really is held by the
        chosen person now, so the log cannot hold choices that never happened. Same permission as asking for
        suggestions, checked against the task's own department.

        Raises:
            TaskNotFoundException: 404, no such task in this company.
            PermissionDeniedException: 403, the caller does not hand out work in the task's department.
            ValidationException: 422, the task is not assigned to that person.
        """
        task = await TaskRepository(self._db).get_task_by_id(task_id)
        if task is None:
            raise TaskNotFoundException()
        department = await DepartmentRepository(self._db).get_department_by_id(task.department_id)
        if department is None:
            raise DepartmentNotFoundException()
        await refuse_unless_may_hand_out(self._db, caller, department)

        if task.assigned_to_employee_id != chosen_employee_id:
            raise ValidationException(message="That task is not assigned to this person, so there is nothing to record")

        rank = None
        if chosen_employee_id in shown:
            rank = shown.index(chosen_employee_id) + 1

        await TriageChoiceRepository(self._db).create_choice(
            {
                "organization_id": caller.organization_id,
                "task_id": task_id,
                "chosen_by_user_id": caller.user_id,
                "chosen_employee_id": chosen_employee_id,
                # Stored as text: JSON has no UUID type.
                "shown_employee_ids": [str(employee_id) for employee_id in shown],
                "rank_of_chosen": rank,
            }
        )
        return rank

    async def _collect_facts(
        self,
        people: list,
        department_id: uuid.UUID,
        kpi_id: uuid.UUID | None,
        workflow_step_id: uuid.UUID | None,
        now: datetime,
    ) -> list[PersonFacts]:
        """One PersonFacts card per eligible person, filled in from the repository.

        ``people`` is the repository's list of (employee, role title) pairs. The cards also carry the title and the
        clock-in time, which the answer needs but the scoring does not. Whole days are used for "days since a task".
        """
        ids = [employee.id for employee, title in people]
        head_id = await self._repo.get_department_head_id(department_id)
        clock_ins = await self._repo.get_clock_in_times(ids)
        open_counts = await self._repo.get_open_task_counts(ids, now)
        similar = await self._repo.get_similar_task_counts(
            ids, kpi_id, workflow_step_id, now - timedelta(days=EXPERIENCE_DAYS)
        )
        last_dates = await self._repo.get_last_task_dates(ids)

        cards = []
        for employee, title in people:
            open_count, overdue_count = open_counts.get(employee.id, (0, 0))
            finished, on_time = similar.get(employee.id, (0, 0))
            last_date = last_dates.get(employee.id)
            days_since = None
            if last_date is not None:
                days_since = (now - last_date).days

            card = PersonFacts(
                employee_id=employee.id,
                name=employee.first_name + " " + employee.last_name,
                is_head=(employee.id == head_id),
                clocked_in=(employee.id in clock_ins),
                open_tasks=open_count,
                overdue_tasks=overdue_count,
                similar_finished=finished,
                similar_on_time=on_time,
                days_since_last_task=days_since,
                position_title=title,
                clocked_in_at=clock_ins.get(employee.id),
            )
            cards.append(card)
        return cards

    async def suggest_owners(
        self,
        department_id: uuid.UUID,
        kpi_id: uuid.UUID | None,
        workflow_step_id: uuid.UUID | None,
        leave_out_employee_id: uuid.UUID | None,
        now: datetime,
        due_at: datetime | None = None,
    ) -> SuggestionsResponse:
        """The best people to give a task of this department to, with the reasons.

        ``leave_out_employee_id`` is the current owner when the task already exists. ``now`` is passed in, never
        read here, so a test can choose any moment. Nothing is stored.
        """
        people = await self._repo.list_eligible_people(department_id, leave_out_employee_id)
        can_compare = kpi_id is not None or workflow_step_id is not None
        if len(people) == 0:
            return SuggestionsResponse(suggestions=[], notes=notes_for([], can_compare))

        cards = await self._collect_facts(people, department_id, kpi_id, workflow_step_id, now)
        urgent = is_urgent(due_at, now)
        ranked = rank_people(cards, can_compare, urgent)
        # Worked out over everyone eligible, because it depends on what the whole team can take.
        backup = head_is_backup(cards, urgent)

        suggestions = []
        for card, _points in ranked[:MAX_SUGGESTIONS]:
            suggestions.append(
                SuggestedPerson(
                    employee_id=card.employee_id,
                    name=card.name,
                    position_title=card.position_title,
                    is_department_head=card.is_head,
                    clocked_in=card.clocked_in,
                    clocked_in_at=card.clocked_in_at,
                    reasons=reasons_for(card, can_compare, urgent, backup),
                )
            )
        # The notes look at everyone eligible, not only the three shown (for example "nobody has clocked in").
        return SuggestionsResponse(suggestions=suggestions, notes=notes_for(cards, can_compare, urgent))
