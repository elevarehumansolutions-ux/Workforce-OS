"""What the confirm-delete windows receive and send."""

import uuid
from typing import Literal

from pydantic import BaseModel


class DepartmentAttachments(BaseModel):
    """Everything attached to a department, by name. Empty lists mean nothing of that kind."""

    roles_with_people: list[str]
    empty_roles: list[str]
    open_tasks: list[str]
    kpis: list[str]
    workflow_templates: list[str]
    running_cases: list[str]
    pending_recommendations: int


class DepartmentRemovalRequest(BaseModel):
    """The choices made in the window."""

    # Needed when there are people to move, or tasks to move.
    move_to_department_id: uuid.UUID | None = None
    open_tasks: Literal["move", "cancel"] = "move"


class RoleAttachments(BaseModel):
    """Everything attached to a role, by name."""

    people: list[str]
    roles_reporting_to_it: list[str]
    pending_recommendations: int


class RoleRemovalRequest(BaseModel):
    """The choices made in the window."""

    # Needed when people hold the role.
    move_people_to_position_id: uuid.UUID | None = None


class WorkflowAttachments(BaseModel):
    """What deleting a workflow would stop."""

    running_cases: list[str]
    open_tasks: list[str]


class StepAttachments(BaseModel):
    """What deleting a step would cancel."""

    open_tasks: list[str]


class GoalAttachments(BaseModel):
    """What hangs on an objective or a key result. The KPIs stay; only the link goes."""

    key_results: list[str]
    kpis: list[str]
