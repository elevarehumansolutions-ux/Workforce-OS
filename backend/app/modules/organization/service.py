"""Business logic for the organization structure module.

Each service wraps its matching repository, adding not-found checks,
delete-blocked-while-referenced guards, and audit logging around plain CRUD.
Services flush via the repository but never commit — the router commits
after a successful call.
"""

import uuid

from fastapi.encoders import jsonable_encoder
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    AlreadyExistsException,
    DepartmentNotFoundException,
    EmployeeAlreadyHasLoginException,
    EmployeeNotFoundException,
    EmployeeUserAlreadyLinkedException,
    LocationNotFoundException,
    MembershipDeactivatedException,
    PositionNotFoundException,
    ResourceInUseException,
    UserNotFoundException,
    ValidationException,
)
from app.core.schemas import PaginationResponse
from app.modules.audit_and_notification.enums import NotificationCategory
from app.modules.audit_and_notification.service import AuditService, NotificationService
from app.modules.tenancy_identity.enums import MembershipRole
from app.modules.tenancy_identity.models import Membership
from app.modules.tenancy_identity.service import MembershipService

from .enums import EmployeeStatus
from .models import Department, Employee, Location, Position
from .repository import DepartmentRepository, EmployeeRepository, LocationRepository, PositionRepository


def _snapshot(instance, fields) -> dict:
    """Capture a JSON-safe snapshot of an ORM instance's current values.

    Used for the audit log's 'old' side of a before/after diff.

    Args:
        instance: The ORM instance to read attribute values from.
        fields: Names of the attributes/columns to include.

    Returns:
        A JSON-encodable dict mapping each field name to its current value.
    """
    return jsonable_encoder({field: getattr(instance, field, None) for field in fields})


_DEPARTMENT_NAME_INDEX = "uq_departments_org_name_active"


def _is_duplicate_department_name(error: IntegrityError) -> bool:
    """Return whether an IntegrityError is the department-name uniqueness violation.

    Matches on the violated index's name rather than assuming any
    IntegrityError on ``departments`` means a duplicate name, so an
    unrelated constraint failure is never mislabelled as one.

    Args:
        error: The IntegrityError raised by the database driver.

    Returns:
        True if the per-organization unique department-name index was violated.
    """
    diag = getattr(error.orig, "diag", None)
    return getattr(diag, "constraint_name", None) == _DEPARTMENT_NAME_INDEX


# What else can still point at a department, besides roles: (words for the message, how to count them).
# Finished and cancelled tasks, deleted KPIs and archived or deleted templates are history and do not block.
_ATTACHED_TO_DEPARTMENT = [
    (
        "open task(s)",
        "SELECT count(*) FROM tasks WHERE department_id = :department_id AND status IN ('open', 'in_progress')",
    ),
    ("KPI(s)", "SELECT count(*) FROM kpis WHERE department_id = :department_id AND deleted_at IS NULL"),
    (
        "workflow template(s) it owns",
        "SELECT count(*) FROM workflow_templates "
        "WHERE department_id = :department_id AND deleted_at IS NULL AND archived_at IS NULL",
    ),
    (
        "step(s) in workflow templates",
        "SELECT count(*) FROM workflow_steps s JOIN workflow_templates t ON t.id = s.workflow_template_id "
        "WHERE s.deleted_at IS NULL AND t.deleted_at IS NULL AND t.archived_at IS NULL "
        # Its own step, or a step it does together with another department.
        "AND (s.department_id = :department_id OR EXISTS (SELECT 1 FROM workflow_step_participants p "
        "WHERE p.workflow_step_id = s.id AND p.department_id = :department_id))",
    ),
]


class LocationService:
    """Business logic for creating, reading, updating, and deleting locations."""

    def __init__(self, db: AsyncSession):
        """Initialize the service with a session and its collaborators."""
        self._db = db
        self._repo = LocationRepository(db)
        self._audit = AuditService(db)

    async def create_location(
        self, organization_id: uuid.UUID, actor_user_id: uuid.UUID, data: dict
    ) -> Location:
        """Create a location for an organization and record an audit entry.

        Args:
            organization_id: Organization the new location belongs to.
            actor_user_id: User performing the creation, for the audit log.
            data: Field values for the new location.

        Returns:
            The newly created ``Location``.
        """
        location = await self._repo.create_location({**data, "organization_id": organization_id})
        await self._audit.log_action(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action="create",
            entity_type="location",
            entity_id=location.id,
            changes={"old": None, "new": jsonable_encoder(data)},
        )
        return location

    async def get_location_by_id(self, location_id: uuid.UUID) -> Location:
        """Fetch a location by id.

        Args:
            location_id: Id of the location to fetch.

        Returns:
            The matching ``Location``.

        Raises:
            LocationNotFoundException: If no non-deleted location with that
                id exists in the caller's org.
        """
        location = await self._repo.get_location_by_id(location_id)
        if location is None:
            raise LocationNotFoundException()
        return location

    async def list_locations(
        self, organization_id: uuid.UUID, page: int = 1, limit: int = 20
    ) -> PaginationResponse:
        """List non-deleted locations for an organization.

        Args:
            organization_id: Organization to list locations for.
            page: 1-indexed page number.
            limit: Maximum number of rows per page.

        Returns:
            A paginated response wrapping the matching ``Location`` rows.
        """
        return await self._repo.list_locations(organization_id, page, limit)

    async def update_location(
        self, location_id: uuid.UUID, actor_user_id: uuid.UUID, data: dict
    ) -> Location:
        """Apply a partial update to a location and record an audit entry.

        Args:
            location_id: Id of the location to update.
            actor_user_id: User performing the update, for the audit log.
            data: Mapping of field names to their new values.

        Returns:
            The updated ``Location``.

        Raises:
            LocationNotFoundException: If no non-deleted location with that
                id exists in the caller's org.
        """
        location = await self.get_location_by_id(location_id)
        old_data = _snapshot(location, data.keys())
        location = await self._repo.update_location(location, data)
        await self._audit.log_action(
            organization_id=location.organization_id,
            actor_user_id=actor_user_id,
            action="update",
            entity_type="location",
            entity_id=location.id,
            changes={"old": old_data, "new": jsonable_encoder(data)},
        )
        return location

    async def delete_location(self, location_id: uuid.UUID, actor_user_id: uuid.UUID) -> Location:
        """Soft-delete a location and record an audit entry.

        Args:
            location_id: Id of the location to delete.
            actor_user_id: User performing the deletion, for the audit log.

        Returns:
            The soft-deleted ``Location``.

        Raises:
            LocationNotFoundException: If no non-deleted location with that
                id exists in the caller's org.
        """
        location = await self.get_location_by_id(location_id)
        old_data = _snapshot(location, Location.__table__.columns.keys())
        location = await self._repo.soft_delete_location(location)
        await self._audit.log_action(
            organization_id=location.organization_id,
            actor_user_id=actor_user_id,
            action="delete",
            entity_type="location",
            entity_id=location.id,
            changes={"old": old_data, "new": None},
        )
        return location


class DepartmentService:
    """Business logic for creating, reading, updating, and deleting departments."""

    def __init__(self, db: AsyncSession):
        """Initialize the service with a session and its collaborators."""
        self._db = db
        self._repo = DepartmentRepository(db)
        self._employee_repo = EmployeeRepository(db)
        self._audit = AuditService(db)

    async def _validate_department_head(self, employee_id: uuid.UUID) -> None:
        """Check an employee can be named head of a department.

        The head must be an employee of this organization (row-level security
        makes another organization's employee simply not found) and must
        still be active: an offboarded person can't head anything. Any
        active employee qualifies, not only members of the department
        itself (08_DECISIONS.md 2026-10-06).

        Args:
            employee_id: Employee proposed as the department's head.

        Raises:
            EmployeeNotFoundException: If no non-deleted employee with that
                id exists in the caller's org.
            ValidationException: If the employee has been offboarded.
        """
        employee = await self._employee_repo.get_employee_by_id(employee_id)
        if employee is None:
            raise EmployeeNotFoundException()
        if employee.status == EmployeeStatus.INACTIVE.value:
            raise ValidationException(message="An offboarded employee can't head a department")

    async def create_department(
        self, organization_id: uuid.UUID, actor_user_id: uuid.UUID, data: dict
    ) -> Department:
        """Create a department for an organization and record an audit entry.

        Args:
            organization_id: Organization the new department belongs to.
            actor_user_id: User performing the creation, for the audit log.
            data: Field values for the new department.

        Returns:
            The newly created ``Department``.

        Raises:
            AlreadyExistsException: If a non-deleted department with the same
                (normalized) name already exists in the organization.
        """
        try:
            # A SAVEPOINT, so a rejected insert doesn't abort the surrounding
            # transaction (and with it the tenant context set for this request).
            async with self._db.begin_nested():
                department = await self._repo.create_department(
                    {**data, "organization_id": organization_id}
                )
        except IntegrityError as error:
            if _is_duplicate_department_name(error):
                raise AlreadyExistsException(
                    message=f"A department named '{data['name']}' already exists"
                ) from error
            raise
        await self._audit.log_action(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action="create",
            entity_type="department",
            entity_id=department.id,
            changes={"old": None, "new": jsonable_encoder(data)},
        )
        return department

    async def get_department_by_id(self, department_id: uuid.UUID) -> Department:
        """Fetch a department by id.

        Args:
            department_id: Id of the department to fetch.

        Returns:
            The matching ``Department``.

        Raises:
            DepartmentNotFoundException: If no non-deleted department with
                that id exists in the caller's org.
        """
        department = await self._repo.get_department_by_id(department_id)
        if department is None:
            raise DepartmentNotFoundException()
        return department

    async def list_departments(
        self, organization_id: uuid.UUID, page: int = 1, limit: int = 20
    ) -> PaginationResponse:
        """List non-deleted departments for an organization.

        Args:
            organization_id: Organization to list departments for.
            page: 1-indexed page number.
            limit: Maximum number of rows per page.

        Returns:
            A paginated response wrapping the matching ``Department`` rows.
        """
        return await self._repo.list_departments(organization_id, page, limit)

    async def update_department(
        self, department_id: uuid.UUID, actor_user_id: uuid.UUID, data: dict
    ) -> Department:
        """Apply a partial update to a department and record an audit entry.

        Args:
            department_id: Id of the department to update.
            actor_user_id: User performing the update, for the audit log.
            data: Mapping of field names to their new values.

        Returns:
            The updated ``Department``.

        Raises:
            DepartmentNotFoundException: If no non-deleted department with
                that id exists in the caller's org.
            AlreadyExistsException: If renaming would duplicate another
                non-deleted department's (normalized) name in the org.
            EmployeeNotFoundException: If ``head_employee_id`` is not an
                employee of the caller's org.
            ValidationException: If ``head_employee_id`` is an offboarded
                employee.
        """
        department = await self.get_department_by_id(department_id)
        if data.get("head_employee_id") is not None:
            await self._validate_department_head(data["head_employee_id"])
        old_data = _snapshot(department, data.keys())
        try:
            async with self._db.begin_nested():
                department = await self._repo.update_department(department, data)
        except IntegrityError as error:
            if _is_duplicate_department_name(error):
                raise AlreadyExistsException(
                    message=f"A department named '{data['name']}' already exists"
                ) from error
            raise
        await self._audit.log_action(
            organization_id=department.organization_id,
            actor_user_id=actor_user_id,
            action="update",
            entity_type="department",
            entity_id=department.id,
            changes={"old": old_data, "new": jsonable_encoder(data)},
        )
        return department

    async def delete_department(self, department_id: uuid.UUID, actor_user_id: uuid.UUID) -> Department:
        """Soft-delete a department, blocking while it is still referenced.

        Deletion is blocked-while-referenced rather than cascaded
        (01_REQUIREMENTS.md §2, 08_DECISIONS.md 2026-09-07).

        Args:
            department_id: Id of the department to delete.
            actor_user_id: User performing the deletion, for the audit log.

        Returns:
            The soft-deleted ``Department``.

        Raises:
            DepartmentNotFoundException: If no non-deleted department with
                that id exists in the caller's org.
            ResourceInUseException: If the department still has active
                positions, open tasks, KPIs or workflow templates or steps,
                or a pending AI suggestion targets it.
        """
        # Blocked-while-referenced, not cascaded (01_REQUIREMENTS.md §2,
        # 08_DECISIONS.md 2026-09-07) — named reason, no silent allow.
        department = await self.get_department_by_id(department_id)

        active_positions = await self._repo.count_active_positions(department_id)
        has_pending_suggestion = await self._repo.has_pending_ai_suggestion(department_id)
        reasons = []
        if active_positions > 0:
            reasons.append(f"{active_positions} active position(s) still assigned")
        for words, query in _ATTACHED_TO_DEPARTMENT:
            count = await self._repo.count_rows_attached(query, department_id)
            if count > 0:
                reasons.append(f"{count} {words}")
        if has_pending_suggestion:
            reasons.append("a pending recommendation still targets it (review it first)")
        if reasons:
            raise ResourceInUseException(message=f"Cannot delete department: {'; '.join(reasons)}")

        old_data = _snapshot(department, Department.__table__.columns.keys())
        department = await self._repo.soft_delete_department(department)
        await self._audit.log_action(
            organization_id=department.organization_id,
            actor_user_id=actor_user_id,
            action="delete",
            entity_type="department",
            entity_id=department.id,
            changes={"old": old_data, "new": None},
        )
        return department

    async def restore_department(self, department_id: uuid.UUID, actor_user_id: uuid.UUID) -> Department:
        """Bring a deleted department back (what "Undo delete" calls).

        Raises:
            DepartmentNotFoundException: If there is no DELETED department with that id in the caller's org.
            AlreadyExistsException: If another department has taken its name since it was deleted.
        """
        department = await self._repo.get_deleted_department_by_id(department_id)
        if department is None:
            raise DepartmentNotFoundException()
        # Read now: if the save below is rejected, the object can no longer be read.
        name = department.name

        # The head may have left while the department was deleted (offboarding only clears live departments).
        if department.head_employee_id is not None:
            head = await EmployeeRepository(self._db).get_employee_by_id(department.head_employee_id)
            if head is None or head.status == EmployeeStatus.INACTIVE:
                department.head_employee_id = None

        try:
            async with self._db.begin_nested():
                department = await self._repo.restore_department(department)
        except IntegrityError as error:
            if _is_duplicate_department_name(error):
                raise AlreadyExistsException(message=f"A department named '{name}' already exists") from error
            raise
        await self._audit.log_action(
            organization_id=department.organization_id,
            actor_user_id=actor_user_id,
            action="reinstate",
            entity_type="department",
            entity_id=department.id,
            changes={"old": None, "new": _snapshot(department, Department.__table__.columns.keys())},
        )
        return department


# Upper bound on how far up the reporting chain a loop check will walk. Real
# org charts are a handful of levels deep; this only exists so bad data can
# never make the walk run forever.
_MAX_HIERARCHY_DEPTH = 100


class PositionService:
    """Business logic for creating, reading, updating, and deleting positions."""

    def __init__(self, db: AsyncSession):
        """Initialize the service with a session and its collaborators."""
        self._db = db
        self._repo = PositionRepository(db)
        self._audit = AuditService(db)
    
    async def _validate_reports_to(
        self, reports_to_position_id: uuid.UUID, position_id: uuid.UUID | None = None
    ) -> None:
        """Check the position a position is to report to is a valid parent.

        Three rules, in order:

        1. The parent must exist in this organization. Row-level security
           makes another organization's position, and a soft-deleted one,
           simply not found; this is what stops a position pointing into
           another tenant's data, since the database's foreign key alone
           would accept that id.
        2. A position cannot report to itself.
        3. It must not create a loop (A reports to B, B reports to A, or any
           longer ring). Found by walking up from the proposed parent through
           its own ``reports_to_position_id`` chain: if the position being
           edited turns up as an ancestor, it would become its own boss.

        Rules 2 and 3 only apply to an *existing* position (``position_id``
        given). A position being created has no id yet, so nothing can
        already point at it. Any position may report to one in another
        department (the CTO in Technology reports to the CEO in Executive).

        Args:
            reports_to_position_id: Position the new or edited one should report to.
            position_id: The position being edited, or ``None`` when creating.

        Raises:
            PositionNotFoundException: If no non-deleted position with that
                id exists in the caller's org.
            ValidationException: If the position would report to itself or
                create a reporting loop.
        """
        parent = await self._repo.get_position_by_id(reports_to_position_id)
        if parent is None:
            raise PositionNotFoundException(
                message="The position it should report to was not found"
            )
        if position_id is None:
            return
        if reports_to_position_id == position_id:
            raise ValidationException(message="A position cannot report to itself")

        # Walk up the existing chain. `visited` and the depth cap mean a ring
        # that already exists in old data (not involving this position) ends
        # the walk instead of hanging it.
        visited: set[uuid.UUID] = set()
        current = parent
        for _ in range(_MAX_HIERARCHY_DEPTH):
            next_id = current.reports_to_position_id
            if next_id is None or current.id in visited:
                return
            if next_id == position_id:
                raise ValidationException(
                    message="That would create a reporting loop: the position would end up reporting to itself"
                )
            visited.add(current.id)
            current = await self._repo.get_position_by_id(next_id)
            if current is None:
                return

    async def create_position(
        self, organization_id: uuid.UUID, actor_user_id: uuid.UUID, data: dict
    ) -> Position:
        """Create a position for an organization and record an audit entry.

        Args:
            organization_id: Organization the new position belongs to.
            actor_user_id: User performing the creation, for the audit log.
            data: Field values for the new position.

        Returns:
            The newly created ``Position``.

        Raises:
            PositionNotFoundException: If ``reports_to_position_id`` is not a
                position of the caller's org.
        """
        await DepartmentService(self._db).get_department_by_id(data["department_id"])
        if data.get("reports_to_position_id") is not None:
            await self._validate_reports_to(data["reports_to_position_id"])
        position = await self._repo.create_position({**data, "organization_id": organization_id})
        await self._audit.log_action(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action="create",
            entity_type="position",
            entity_id=position.id,
            changes={"old": None, "new": jsonable_encoder(data)},
        )
        return position

    async def get_position_by_id(self, position_id: uuid.UUID) -> Position:
        """Fetch a position by id.

        Args:
            position_id: Id of the position to fetch.

        Returns:
            The matching ``Position``.

        Raises:
            PositionNotFoundException: If no non-deleted position with that
                id exists in the caller's org.
        """
        position = await self._repo.get_position_by_id(position_id)
        if position is None:
            raise PositionNotFoundException()
        return position

    async def list_positions(
        self, organization_id: uuid.UUID, page: int = 1, limit: int = 20
    ) -> PaginationResponse:
        """List non-deleted positions for an organization.

        Args:
            organization_id: Organization to list positions for.
            page: 1-indexed page number.
            limit: Maximum number of rows per page.

        Returns:
            A paginated response wrapping the matching ``Position`` rows.
        """
        return await self._repo.list_positions(organization_id, page, limit)

    async def update_position(
        self, position_id: uuid.UUID, actor_user_id: uuid.UUID, data: dict
    ) -> Position:
        """Apply a partial update to a position and record an audit entry.

        Args:
            position_id: Id of the position to update.
            actor_user_id: User performing the update, for the audit log.
            data: Mapping of field names to their new values.

        Returns:
            The updated ``Position``.

        Raises:
            PositionNotFoundException: If no non-deleted position with that
                id exists in the caller's org, or ``reports_to_position_id``
                is not a position of the caller's org.
            ValidationException: If ``reports_to_position_id`` would make the
                position report to itself or create a reporting loop.
        """
        position = await self.get_position_by_id(position_id)
        if data.get("department_id") is not None:
            await DepartmentService(self._db).get_department_by_id(data["department_id"])
        if data.get("reports_to_position_id") is not None:
            await self._validate_reports_to(data["reports_to_position_id"], position_id)
        old_data = _snapshot(position, data.keys())
        position = await self._repo.update_position(position, data)
        await self._audit.log_action(
            organization_id=position.organization_id,
            actor_user_id=actor_user_id,
            action="update",
            entity_type="position",
            entity_id=position.id,
            changes={"old": old_data, "new": jsonable_encoder(data)},
        )
        return position

    async def move_position(
        self, position_id: uuid.UUID, department_id: uuid.UUID, actor_user_id: uuid.UUID
    ) -> Position:
        """Move a role, with the people in it, to another department.

        Anyone in the role who headed the old department stops heading it. Reporting lines, tasks,
        past scores and access levels are not touched.

        Raises:
            PositionNotFoundException / DepartmentNotFoundException: Unknown in this company.
            ValidationException: The role is already in that department.
        """
        position = await self.get_position_by_id(position_id)
        old_department_id = position.department_id
        if department_id == old_department_id:
            raise ValidationException(message="This role is already in that department")
        # Goes through update_position, which checks the department and writes the audit entry.
        position = await self.update_position(position_id, actor_user_id, {"department_id": department_id})

        employees = EmployeeService(self._db)
        for holder in await EmployeeRepository(self._db).list_active_holders(position_id):
            await employees._stop_heading(holder, old_department_id, actor_user_id)
        return position

    async def delete_position(self, position_id: uuid.UUID, actor_user_id: uuid.UUID) -> Position:
        """Soft-delete a position, blocking while it is still referenced.

        Blocked-while-referenced against three independent references: active
        employees holding this position, other positions reporting to it, and
        a pending AI suggestion targeting it. All are checked and reported
        together in a single error.

        Args:
            position_id: Id of the position to delete.
            actor_user_id: User performing the deletion, for the audit log.

        Returns:
            The soft-deleted ``Position``.

        Raises:
            PositionNotFoundException: If no non-deleted position with that
                id exists in the caller's org.
            ResourceInUseException: If the position still has active
                employees assigned to it, positions reporting to it, or a
                pending AI suggestion targeting it.
        """
        # Same blocked-while-referenced rule as DepartmentService.delete_department,
        # checked against two independent references (active employees holding
        # this position, other positions reporting to it) and reported together.
        position = await self.get_position_by_id(position_id)

        active_employees = await self._repo.count_active_employees(position_id)
        direct_reports = await self._repo.count_direct_reports(position_id)
        has_pending_suggestion = await self._repo.has_pending_ai_suggestion(position_id)
        reasons = []
        if active_employees > 0:
            reasons.append(f"{active_employees} active employee(s) still assigned")
        if direct_reports > 0:
            reasons.append(f"{direct_reports} position(s) still reporting to it")
        if has_pending_suggestion:
            reasons.append("a pending recommendation still targets it (review it first)")
        if reasons:
            raise ResourceInUseException(message=f"Cannot delete position: {'; '.join(reasons)}")

        old_data = _snapshot(position, Position.__table__.columns.keys())
        position = await self._repo.soft_delete_position(position)
        await self._audit.log_action(
            organization_id=position.organization_id,
            actor_user_id=actor_user_id,
            action="delete",
            entity_type="position",
            entity_id=position.id,
            changes={"old": old_data, "new": None},
        )
        return position


class EmployeeService:
    """Business logic for creating, reading, updating, offboarding, and reinstating employees."""

    def __init__(self, db: AsyncSession):
        """Initialize the service with a session and its collaborators."""
        self._db = db
        self._repo = EmployeeRepository(db)
        self._department_repo = DepartmentRepository(db)
        self._audit = AuditService(db)
        self._notifications = NotificationService(db)
        self._membership_service = MembershipService(db)

    async def _clear_department_headships(
        self, employee: Employee, actor_user_id: uuid.UUID
    ) -> list[Department]:
        """Un-head every department an offboarded employee was heading.

        A department head must be an active employee, so offboarding clears
        the field on each department they headed, in the same transaction,
        audit-logged per department, and tells the HR administrators so a new
        head can be chosen. Reinstating does not restore it: HR chooses again
        (08_DECISIONS.md 2026-10-06).

        Args:
            employee: The employee just set inactive.
            actor_user_id: User performing the offboarding, for the audit log.

        Returns:
            The departments that lost their head (possibly none).
        """
        departments = await self._department_repo.list_departments_headed_by(employee.id)
        if not departments:
            return []

        for department in departments:
            await self._department_repo.update_department(department, {"head_employee_id": None})
            await self._audit.log_action(
                organization_id=employee.organization_id,
                actor_user_id=actor_user_id,
                action="update",
                entity_type="department",
                entity_id=department.id,
                changes={
                    "old": {"head_employee_id": str(employee.id)},
                    "new": {"head_employee_id": None},
                    "reason": "the department head was offboarded",
                },
            )

        recipients = await self._membership_service.list_active_user_ids_by_role(
            employee.organization_id, MembershipRole.HR_ADMINISTRATOR.value
        )
        if recipients:
            names = ", ".join(department.name for department in departments)
            await self._notifications.notify(
                organization_id=employee.organization_id,
                recipient_user_ids=recipients,
                category=NotificationCategory.SYSTEM,
                title="A department needs a new head",
                body=(
                    f"{employee.first_name} {employee.last_name} was offboarded and no longer "
                    f"heads: {names}. Choose a new department head."
                ),
                link_type="department",
                link_id=departments[0].id if len(departments) == 1 else None,
            )
        return departments

    async def _validate_user_link(self, organization_id: uuid.UUID, user_id: uuid.UUID) -> None:
        """Check a user can be linked to an employee in this organization.

        Args:
            organization_id: Organization the employee belongs to.
            user_id: User being linked.

        Raises:
            UserNotFoundException: If the user has no membership in this
                organization.
            MembershipDeactivatedException: If the user's membership in
                this organization is deactivated.
            EmployeeUserAlreadyLinkedException: If another non-deleted
                employee in this organization is already linked to the user.
        """
        membership = await self._membership_service.get_membership(user_id, organization_id)
        if membership is None:
            raise UserNotFoundException()
        if membership.deactivated_at is not None:
            raise MembershipDeactivatedException()

        if await self._repo.get_employee_by_user_id(user_id) is not None:
            raise EmployeeUserAlreadyLinkedException()

    async def create_employee(
        self, organization_id: uuid.UUID, actor_user_id: uuid.UUID, data: dict
    ) -> Employee:
        """Create an employee for an organization and record an audit entry.

        Args:
            organization_id: Organization the new employee belongs to.
            actor_user_id: User performing the creation, for the audit log.
            data: Field values for the new employee.

        Returns:
            The newly created ``Employee``.
        """
        await PositionService(self._db).get_position_by_id(data["position_id"])
        if data.get("user_id") is not None:
            await self._validate_user_link(organization_id, data["user_id"])
        employee = await self._repo.create_employee({**data, "organization_id": organization_id})
        await self._audit.log_action(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action="create",
            entity_type="employee",
            entity_id=employee.id,
            changes={"old": None, "new": jsonable_encoder(data)},
        )
        await self._link_managers_automatically(employee, actor_user_id)
        return employee

    async def make_head_of_their_department(self, employee: Employee, actor_user_id: uuid.UUID) -> None:
        """Name this employee the head of the department their position belongs to.

        Replaces any current head (the Add Employee screen asks first). Goes through the
        department service, so its own rules and its audit entry apply.
        """
        position = await PositionRepository(self._db).get_position_by_id(employee.position_id)
        if position is None:
            return
        await DepartmentService(self._db).update_department(
            position.department_id, actor_user_id, {"head_employee_id": employee.id}
        )

    async def _set_manager_automatically(
        self, employee: Employee, manager: Employee, actor_user_id: uuid.UUID, reason: str
    ) -> None:
        """Give an employee who has no manager the given one, and record why in the audit log."""
        await self._repo.update_employee(employee, {"manager_id": manager.id})
        await self._audit.log_action(
            organization_id=employee.organization_id,
            actor_user_id=actor_user_id,
            action="update",
            entity_type="employee",
            entity_id=employee.id,
            changes={
                "old": {"manager_id": None},
                "new": {"manager_id": str(manager.id)},
                "reason": reason,
            },
        )

    async def _link_managers_automatically(self, employee: Employee, actor_user_id: uuid.UUID) -> None:
        """Fill in empty "Reporting Manager" fields from the position chart, never overwriting one.

        The chart already says which role reports to which, so who someone's manager is can usually
        be read from it. Two things happen, and both only when it is unambiguous:

        1. The new person has no manager: if exactly ONE active person holds the role above theirs,
           that person becomes their manager.
        2. If the new person is the ONLY holder of their role, everyone in the roles below it who has
           no manager yet is linked to them (this is how a boss added last still gets their team).

        A role held by several people is never used: which of them is the manager is a human
        choice. A manager someone was given by hand is never changed.
        """
        if employee.position_id is None or employee.status != EmployeeStatus.ACTIVE:
            return

        # 1. This person's own manager.
        if employee.manager_id is None:
            position = await PositionRepository(self._db).get_position_by_id(employee.position_id)
            if position is not None and position.reports_to_position_id is not None:
                bosses = await self._repo.list_active_holders(position.reports_to_position_id)
                bosses = [boss for boss in bosses if boss.id != employee.id]
                if len(bosses) == 1:
                    await self._set_manager_automatically(
                        employee, bosses[0], actor_user_id, "the only person holding the role above"
                    )

        # 2. The people below this one.
        holders = await self._repo.list_active_holders(employee.position_id)
        if len(holders) != 1 or holders[0].id != employee.id:
            return
        for report in await self._repo.list_unmanaged_reports_of_role(employee.position_id):
            if report.id != employee.id:
                await self._set_manager_automatically(
                    report, employee, actor_user_id, "the only person holding the role above, now filled"
                )

    async def get_employee_by_id(self, employee_id: uuid.UUID) -> Employee:
        """Fetch an employee by id.

        Args:
            employee_id: Id of the employee to fetch.

        Returns:
            The matching ``Employee``.

        Raises:
            EmployeeNotFoundException: If no non-deleted employee with that
                id exists in the caller's org.
        """
        employee = await self._repo.get_employee_by_id(employee_id)
        if employee is None:
            raise EmployeeNotFoundException()
        return employee

    async def list_employees(
        self,
        organization_id: uuid.UUID,
        location_id: uuid.UUID | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> PaginationResponse:
        """List non-deleted employees for an organization.

        Args:
            organization_id: Organization to list employees for.
            location_id: If given, restrict results to this location.
            page: 1-indexed page number.
            limit: Maximum number of rows per page.

        Returns:
            A paginated response wrapping the matching ``Employee`` rows.
        """
        return await self._repo.list_employees(organization_id, location_id, page, limit)

    async def get_invite_statuses(self, employees: list[Employee]) -> dict[uuid.UUID, str]:
        """Say which employees have an invite that hasn't been accepted yet.

        Only employees without a login can be waiting on one, so those with
        a ``user_id`` are skipped.

        Args:
            employees: Employees about to be returned to a client.

        Returns:
            ``{employee_id: "pending" | "expired"}``; employees with no
            waiting invite are absent.
        """
        waiting_ids = [e.id for e in employees if e.user_id is None]
        if not waiting_ids:
            return {}
        return await self._membership_service.get_employee_invite_statuses(
            employees[0].organization_id, waiting_ids
        )

    async def list_members_without_employee(
        self, organization_id: uuid.UUID, page: int = 1, limit: int = 20
    ) -> PaginationResponse:
        """List active org members who have no employee record.

        Args:
            organization_id: Organization to list members for.
            page: 1-indexed page number.
            limit: Maximum number of rows per page.

        Returns:
            A paginated response wrapping the matching ``Membership`` rows.
        """
        return await self._repo.list_members_without_employee(organization_id, page, limit)

    async def update_employee(
        self, employee_id: uuid.UUID, actor_user_id: uuid.UUID, data: dict
    ) -> Employee:
        """Apply a partial update to an employee and record an audit entry.

        Args:
            employee_id: Id of the employee to update.
            actor_user_id: User performing the update, for the audit log.
            data: Mapping of field names to their new values.

        Returns:
            The updated ``Employee``.

        Raises:
            EmployeeNotFoundException: If no non-deleted employee with that
                id exists in the caller's org.
        """
        employee = await self.get_employee_by_id(employee_id)
        if data.get("position_id") is not None:
            await PositionService(self._db).get_position_by_id(data["position_id"])
        old_data = _snapshot(employee, data.keys())
        employee = await self._repo.update_employee(employee, data)
        await self._audit.log_action(
            organization_id=employee.organization_id,
            actor_user_id=actor_user_id,
            action="update",
            entity_type="employee",
            entity_id=employee.id,
            changes={"old": old_data, "new": jsonable_encoder(data)},
        )
        if "position_id" in data:
            # Moved to another role: the chart may now say who their manager is, or who reports to them.
            await self._link_managers_automatically(employee, actor_user_id)
        return employee

    async def _stop_heading(
        self, employee: Employee, department_id: uuid.UUID, actor_user_id: uuid.UUID
    ) -> None:
        """If this person heads that department, leave it without a head (they are moving out)."""
        for department in await self._department_repo.list_departments_headed_by(employee.id):
            if department.id == department_id:
                await DepartmentService(self._db).update_department(
                    department.id, actor_user_id, {"head_employee_id": None}
                )

    async def _manager_for_role(self, position: Position, employee_id: uuid.UUID) -> uuid.UUID | None:
        """The one active person holding the role above this one, or None if that is not clear."""
        if position.reports_to_position_id is None:
            return None
        bosses = await self._repo.list_active_holders(position.reports_to_position_id)
        bosses = [boss for boss in bosses if boss.id != employee_id]
        if len(bosses) == 1:
            return bosses[0].id
        return None

    async def move_employee(
        self, employee_id: uuid.UUID, position_id: uuid.UUID, actor_user_id: uuid.UUID
    ) -> Employee:
        """Move an active employee to another role, possibly in another department.

        Everything happens in one transaction: leaving a department ends the person's headship of
        it, and their manager becomes the new role's manager (empty if that is not clear). Their
        tasks, past scores and login access level are not touched.

        Raises:
            EmployeeNotFoundException / PositionNotFoundException: Unknown in this company.
            ValidationException: The employee is offboarded or already holds that role.
        """
        employee = await self.get_employee_by_id(employee_id)
        if employee.status != EmployeeStatus.ACTIVE:
            raise ValidationException(message="An offboarded employee can't be moved. Reinstate them first.")
        positions = PositionService(self._db)
        new_position = await positions.get_position_by_id(position_id)
        if new_position.id == employee.position_id:
            raise ValidationException(message="They already hold that role")

        old_position = await PositionRepository(self._db).get_position_by_id(employee.position_id)
        if old_position is not None and old_position.department_id != new_position.department_id:
            await self._stop_heading(employee, old_position.department_id, actor_user_id)

        changes = {
            "position_id": new_position.id,
            "manager_id": await self._manager_for_role(new_position, employee.id),
        }
        old_data = _snapshot(employee, changes.keys())
        employee = await self._repo.update_employee(employee, changes)
        await self._audit.log_action(
            organization_id=employee.organization_id,
            actor_user_id=actor_user_id,
            action="update",
            entity_type="employee",
            entity_id=employee.id,
            changes={"old": old_data, "new": jsonable_encoder(changes), "reason": "moved to another role"},
        )
        # If they are the only holder of the new role, people below it with no manager get them.
        await self._link_managers_automatically(employee, actor_user_id)
        return employee

    async def link_user(
        self, employee_id: uuid.UUID, user_id: uuid.UUID, actor_user_id: uuid.UUID
    ) -> Employee:
        """Link a login to an existing employee that does not have one.

        One-way by design: ``user_id`` is never cleared or swapped once set,
        because offboarding finds the login to deactivate through it.

        Args:
            employee_id: Id of the employee to link.
            user_id: User to link as this employee's login.
            actor_user_id: User performing the link, for the audit log.

        Returns:
            The updated ``Employee``.

        Raises:
            EmployeeNotFoundException: If no non-deleted employee with that
                id exists in the caller's org.
            EmployeeAlreadyHasLoginException: If the employee already has a
                login linked.
        """
        employee = await self.get_employee_by_id(employee_id)
        if employee.user_id is not None:
            raise EmployeeAlreadyHasLoginException()
        return await self._attach_user(employee, user_id, actor_user_id)

    async def _attach_user(
        self, employee: Employee, user_id: uuid.UUID, actor_user_id: uuid.UUID
    ) -> Employee:
        """Validate a user, set it as the employee's login, and audit-log it.

        Args:
            employee: Employee with no login yet.
            user_id: User to attach.
            actor_user_id: User performing the link, for the audit log.

        Returns:
            The updated ``Employee``.

        Raises:
            UserNotFoundException: If the user is not a member of the org.
            MembershipDeactivatedException: If the user's membership is
                deactivated.
            EmployeeUserAlreadyLinkedException: If another employee already
                holds the user.
        """
        await self._validate_user_link(employee.organization_id, user_id)
        employee = await self._repo.update_employee(employee, {"user_id": user_id})
        await self._audit.log_action(
            organization_id=employee.organization_id,
            actor_user_id=actor_user_id,
            action="link_user",
            entity_type="employee",
            entity_id=employee.id,
            changes={"old": {"user_id": None}, "new": {"user_id": str(user_id)}},
        )
        return employee

    async def grant_login(
        self, employee_id: uuid.UUID, role: str, actor_user_id: uuid.UUID
    ) -> tuple[str, Employee, str | None]:
        """Give an employee login access: link their account or send an invite.

        Uses the employee's ``work_email``. The outcome depends on that email:

        - an active member of this org already has it: the employee is linked
          to them now, their role is left unchanged (``"linked"``);
        - a user has it but no membership here: they are added with ``role``
          and linked now (``"added"``); a deactivated member is refused
          instead, since bringing them back is the reactivate action;
        - nobody has it: an invite carrying this employee is created
          (``"invited"``); accepting it links the new user. Calling this
          again replaces the pending invite, which is how a resend works.

        Args:
            employee_id: Employee to give login access.
            role: Role to grant when a membership or invite is created.
            actor_user_id: User performing the action, for the audit log.

        Returns:
            ``(outcome, employee, raw_invite_token)``; the token is set only
            for ``"invited"``, so the caller can send the email after commit.

        Raises:
            EmployeeNotFoundException: If no non-deleted employee with that
                id exists in the caller's org.
            EmployeeAlreadyHasLoginException: If the employee already has a
                login linked.
            MembershipDeactivatedException: If the email belongs to a
                member who is deactivated in this organization.
            ValidationException: If the employee is offboarded.
        """
        employee = await self.get_employee_by_id(employee_id)
        if employee.user_id is not None:
            raise EmployeeAlreadyHasLoginException()
        if employee.status == EmployeeStatus.INACTIVE.value:
            raise ValidationException(message="Reinstate this employee before granting login access")

        email = employee.work_email.strip()
        existing = await self._membership_service.get_membership_by_email(email, employee.organization_id)
        if existing is not None and existing.deactivated_at is None:
            employee = await self._attach_user(employee, existing.user_id, actor_user_id)
            return "linked", employee, None

        outcome, result = await self._membership_service.invite_teammate(
            organization_id=employee.organization_id,
            invited_by_user_id=actor_user_id,
            email=email,
            role=role,
            employee_id=employee.id,
            # The employee record already has the name: the accept page shows it, nobody types it twice.
            invitee_name=f"{employee.first_name} {employee.last_name}".strip(),
        )
        if outcome == "added":
            employee = await self._attach_user(employee, result.user_id, actor_user_id)
            return "added", employee, None
        return "invited", employee, result.raw_token

    async def link_accepted_invite(self, employee_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Link a newly created user to the employee their invite was for.

        Called while accepting an invite, so it must never raise: a person
        who accepted a valid invite is not locked out because the employee
        record changed in the meantime. If the employee is gone, offboarded,
        or already has a login, nothing is linked and HR links manually.

        Args:
            employee_id: Employee stored on the accepted invite.
            user_id: The user just created from the invite.

        Returns:
            ``True`` if the user was linked, ``False`` if it was skipped.
        """
        employee = await self._repo.get_employee_by_id(employee_id)
        if (
            employee is None
            or employee.user_id is not None
            or employee.status == EmployeeStatus.INACTIVE.value
        ):
            return False
        await self._repo.update_employee(employee, {"user_id": user_id})
        await self._audit.log_action(
            organization_id=employee.organization_id,
            actor_user_id=user_id,
            action="link_user",
            entity_type="employee",
            entity_id=employee.id,
            changes={"old": {"user_id": None}, "new": {"user_id": str(user_id)}},
        )
        return True

    async def offboard_employee(self, employee_id: uuid.UUID, caller: Membership) -> Employee:
        """Offboard an employee: set them inactive and deactivate their login.

        Dedicated offboarding action (08_DECISIONS.md 2026-09-20), not a
        generic status PATCH. If the employee has login access, deactivates
        their linked ``Membership`` in the same transaction, going through
        ``MembershipService.update_membership`` so its guardrails apply (an
        HR Administrator can't offboard themselves or the org's Owner this
        way). Does not block on the employee having direct reports (same
        decision) — that count is informational only, logged for context.

        Args:
            employee_id: Id of the employee to offboard.
            caller: The acting membership; passed through so
                ``MembershipService`` guardrails apply when deactivating a
                linked membership.

        Returns:
            The updated, now-inactive ``Employee``.

        Raises:
            EmployeeNotFoundException: If no non-deleted employee with that
                id exists in the caller's org.
            ValidationException: If the employee is already offboarded.
        """
        employee = await self.get_employee_by_id(employee_id)
        if employee.status == EmployeeStatus.INACTIVE.value:
            raise ValidationException(message="Employee is already offboarded")

        old_status = employee.status
        employee = await self._repo.update_employee(employee, {"status": EmployeeStatus.INACTIVE.value})

        membership_deactivated = False
        if employee.user_id is not None:
            membership = await self._membership_service.get_membership(
                employee.user_id, employee.organization_id
            )
            if membership is not None and membership.deactivated_at is None:
                await self._membership_service.update_membership(
                    target=membership, caller=caller, role=None, is_deactivated=True
                )
                membership_deactivated = True

        cleared_departments = await self._clear_department_headships(employee, caller.user_id)

        direct_reports = await self._repo.count_direct_reports(employee_id)
        await self._audit.log_action(
            organization_id=employee.organization_id,
            actor_user_id=caller.user_id,
            action="offboard",
            entity_type="employee",
            entity_id=employee.id,
            changes={
                "old": {"status": old_status},
                "new": {"status": employee.status},
                "membership_deactivated": membership_deactivated,
                "direct_reports_at_time": direct_reports,
                "departments_head_cleared": [str(d.id) for d in cleared_departments],
            },
        )
        return employee

    async def reinstate_employee(self, employee_id: uuid.UUID, caller: Membership) -> Employee:
        """Reinstate a previously offboarded employee.

        Mirror of ``offboard_employee`` — reverses a termination (wrongful
        termination, rehire). Restores active status and re-enables login
        access if it was deactivated by an earlier offboard.

        Args:
            employee_id: Id of the employee to reinstate.
            caller: The acting membership; passed through so
                ``MembershipService`` guardrails apply when reactivating a
                linked membership.

        Returns:
            The updated, now-active ``Employee``.

        Raises:
            EmployeeNotFoundException: If no non-deleted employee with that
                id exists in the caller's org.
            ValidationException: If the employee is already active.
        """
        employee = await self.get_employee_by_id(employee_id)
        if employee.status == EmployeeStatus.ACTIVE.value:
            raise ValidationException(message="Employee is already active")

        old_status = employee.status
        employee = await self._repo.update_employee(employee, {"status": EmployeeStatus.ACTIVE.value})

        membership_reactivated = False
        if employee.user_id is not None:
            membership = await self._membership_service.get_membership(
                employee.user_id, employee.organization_id
            )
            if membership is not None and membership.deactivated_at is not None:
                await self._membership_service.update_membership(
                    target=membership, caller=caller, role=None, is_deactivated=False
                )
                membership_reactivated = True

        await self._audit.log_action(
            organization_id=employee.organization_id,
            actor_user_id=caller.user_id,
            action="reinstate",
            entity_type="employee",
            entity_id=employee.id,
            changes={
                "old": {"status": old_status},
                "new": {"status": employee.status},
                "membership_reactivated": membership_reactivated,
            },
        )
        return employee
