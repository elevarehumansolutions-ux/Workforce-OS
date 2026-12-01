"""Data-access layer for audit log entries and in-app notifications."""

import logging
import uuid
from datetime import datetime, UTC

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.tenancy_identity.models import Membership, User
from .models import AuditLog, Notification
from .enums import NotificationCategory
from app.core.pagination import paginate_cursor
from app.core.exceptions import NotificationNotFoundException

logger = logging.getLogger(__name__)


class AuditRepository:
    """Persistence layer for :class:`~app.modules.audit_and_notification.models.AuditLog` rows."""

    def __init__(self, db: AsyncSession):
        """Initialize the repository with an async database session."""
        self._db = db

    async def create_audit_log(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID | None = None,
        action: str,
        entity_type: str,
        entity_id: uuid.UUID,
        changes: dict | None = None,
    ) -> AuditLog:
        """Build, add, and flush a new audit log row.

        Does not commit — the caller's transaction controls durability.

        Args:
            organization_id: Organization the logged action belongs to.
            actor_user_id: User who performed the action, or ``None`` if
                the action wasn't performed by an authenticated user.
            action: Short description/name of the action performed.
            entity_type: Type of the entity the action was performed on.
            entity_id: Id of the entity the action was performed on.
            changes: Optional JSON-serializable diff of what changed.

        Returns:
            The newly created and refreshed ``AuditLog`` instance.

        """
        audit_log = AuditLog(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            changes=changes,
        )
        self._db.add(audit_log)
        await self._db.flush()
        await self._db.refresh(audit_log)
        return audit_log
    
    async def list_audit_log(
        self,
        organization_id: uuid.UUID,
        entity_type: str | None = None,
        entity_id: uuid.UUID | None = None,
        actor_user_id: uuid.UUID | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        cursor: str | None = None,
        limit: int = 20,
    ) -> dict:
        """List audit log rows for an organization, cursor-paginated and filtered.

        Args:
            organization_id: Organization whose audit trail is being read.
            entity_type: If given, only rows for this entity type.
            entity_id: If given, only rows for this entity id.
            actor_user_id: If given, only rows performed by this user.
            date_from: If given, only rows created on/after this time.
            date_to: If given, only rows created on/before this time.
            cursor: Opaque pagination cursor from a previous page, if any.
            limit: Maximum number of rows to return in this page.

        Returns:
            The cursor-paginated result dict produced by ``paginate_cursor``.

        """
        query = select(AuditLog).where(AuditLog.organization_id == organization_id)
        if entity_type is not None:
            query = query.where(AuditLog.entity_type == entity_type)
        if entity_id is not None:
            query = query.where(AuditLog.entity_id == entity_id)
        if actor_user_id is not None:
            query = query.where(AuditLog.actor_user_id == actor_user_id)
        if date_from is not None:
            query = query.where(AuditLog.created_at >= date_from)
        if date_to is not None:
            query = query.where(AuditLog.created_at <= date_to)

        return await paginate_cursor(query, self._db, AuditLog, cursor=cursor, limit=limit)

    async def get_current_labels(
        self, entity_type: str, entity_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, str]:
        """Today's label for entities of one kind, including deleted ones (their row stays).

        Used only for audit rows whose stored ``changes`` did not contain a name. Kinds with no
        simple name (or no lookup yet) return nothing, and the screen falls back to the kind.
        """
        if not entity_ids:
            return {}
        # Imported here, not at the top: these modules import this one, so a top-level import
        # could loop.
        from app.modules.kpis.models import KPI
        from app.modules.okrs.models import OKR, KeyResult
        from app.modules.organization.models import Department, Employee, Location, Position
        from app.modules.tasks.models import Task
        from app.modules.workflow.models import WorkflowTemplate

        simple = {
            "department": (Department, Department.name),
            "position": (Position, Position.title),
            "location": (Location, Location.name),
            "kpi": (KPI, KPI.name),
            "okr": (OKR, OKR.title),
            "key_result": (KeyResult, KeyResult.description),
            "task": (Task, Task.title),
            "workflow_template": (WorkflowTemplate, WorkflowTemplate.name),
        }
        labels: dict[uuid.UUID, str] = {}
        if entity_type == "employee":
            result = await self._db.execute(
                select(Employee.id, Employee.first_name, Employee.last_name, Employee.work_email).where(
                    Employee.id.in_(entity_ids)
                )
            )
            for row_id, first, last, email in result.all():
                labels[row_id] = f"{first} {last} ({email})"
        elif entity_type == "membership":
            result = await self._db.execute(
                select(Membership.id, User.full_name, User.email)
                .join(User, User.id == Membership.user_id)
                .where(Membership.id.in_(entity_ids))
            )
            for row_id, name, email in result.all():
                labels[row_id] = f"{name} ({email})"
        elif entity_type in simple:
            model, column = simple[entity_type]
            result = await self._db.execute(select(model.id, column).where(model.id.in_(entity_ids)))
            for row_id, text in result.all():
                if text:
                    labels[row_id] = str(text)
        return labels

    async def get_names_for_ids(
        self, organization_id: uuid.UUID, wanted: dict[str, list[uuid.UUID]]
    ) -> dict[uuid.UUID, str]:
        """``{id: name}`` for ids mentioned inside audit changes, one query per kind of thing.

        Deleted things keep their name (their row stays). A role is named with its department,
        and a person by name only. Row-level security keeps every lookup inside the company.
        """
        # Imported here, not at the top: these modules import this one.
        from app.modules.organization.models import Department, Employee, Position

        names: dict[uuid.UUID, str] = {}
        for kind, ids in wanted.items():
            if kind == "user":
                names.update(await self.get_actor_names(organization_id, ids))
            elif kind == "employee":
                result = await self._db.execute(
                    select(Employee.id, Employee.first_name, Employee.last_name).where(Employee.id.in_(ids))
                )
                for row_id, first, last in result.all():
                    names[row_id] = f"{first} {last}"
            elif kind == "position":
                result = await self._db.execute(
                    select(Position.id, Position.title, Department.name)
                    .join(Department, Department.id == Position.department_id)
                    .where(Position.id.in_(ids))
                )
                for row_id, title, department in result.all():
                    names[row_id] = f"{title} ({department})"
            else:
                names.update(await self.get_current_labels(kind, ids))
        return names

    async def get_actor_names(
        self, organization_id: uuid.UUID, user_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, str]:
        """Return ``{user_id: full_name}`` for the given users who belong to this organization.

        Joining the membership keeps the lookup inside the organization: a user id that
        is not a member here (should never happen) gets no name rather than leaking one.
        """
        if not user_ids:
            return {}
        result = await self._db.execute(
            select(User.id, User.full_name)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.organization_id == organization_id)
            .where(User.id.in_(user_ids))
        )
        names: dict[uuid.UUID, str] = {}
        for user_id, full_name in result.all():
            names[user_id] = full_name
        return names



class NotificationRepository:
    """Persistence layer for :class:`~app.modules.audit_and_notification.models.Notification` rows."""

    def __init__(self, db: AsyncSession):
        """Initialize the repository with an async database session."""
        self._db = db

    async def create_notifications(
        self,
        *,
        organization_id: uuid.UUID,
        recipient_user_ids: list[uuid.UUID],
        category: NotificationCategory,
        title: str,
        body: str | None = None,
        link_type: str | None = None,
        link_id: uuid.UUID | None = None,
    ) -> list[Notification]:
        """Create and flush one notification row per recipient in bulk.

        Args:
            organization_id: Organization the notifications belong to.
            recipient_user_ids: Users to notify — one row is created per id.
            category: Notification category (see ``NotificationCategory``).
            title: Notification title shown to the recipient.
            body: Optional longer notification body text.
            link_type: Optional type of entity this notification links to.
            link_id: Optional id of the entity this notification links to.

        Returns:
            The newly created ``Notification`` rows, one per recipient.

        """
        rows = [
            Notification(
                organization_id=organization_id,
                recipient_user_id=recipient_id,
                category=category,
                title=title,
                body=body,
                link_type=link_type,
                link_id=link_id,
            )
            for recipient_id in recipient_user_ids
        ]
        self._db.add_all(rows)
        await self._db.flush()
        return rows

    async def list_notifications(
        self,
        organization_id: uuid.UUID,
        recipient_user_id: uuid.UUID,
        category: NotificationCategory | None = None,
        unread: bool = False,
    ) -> list[Notification]:
        """List a recipient's notifications for an org, newest first.

        Args:
            organization_id: Organization the notifications belong to.
            recipient_user_id: User whose notification stream is read.
            category: If given, only notifications of this category.
            unread: If True, only notifications with no ``read_at`` set.

        Returns:
            The matching ``Notification`` rows ordered by ``created_at`` desc.

        """
        query = select(Notification).where(
            Notification.organization_id == organization_id,
            Notification.recipient_user_id == recipient_user_id,
        )
        if category is not None:
            query = query.where(Notification.category == category)
        if unread:
            query = query.where(Notification.read_at.is_(None))
        query = query.order_by(Notification.created_at.desc())

        result = await self._db.execute(query)
        return list(result.scalars().all())

    async def count_unread(self, organization_id: uuid.UUID, recipient_user_id: uuid.UUID) -> int:
        """How many notifications the recipient has not read yet (what the bell shows)."""
        query = select(func.count()).select_from(Notification).where(
            Notification.organization_id == organization_id,
            Notification.recipient_user_id == recipient_user_id,
            Notification.read_at.is_(None),
        )
        result = await self._db.execute(query)
        return result.scalar_one()

    async def mark_read(
        self,
        notification_id: uuid.UUID,
        recipient_user_id: uuid.UUID,
    ) -> Notification:
        """Mark a single notification read, scoped to its recipient.

        Logs a warning and raises if no matching row is found, since that
        indicates either stale client state or a user probing another
        user's notification ids.

        Args:
            notification_id: Id of the notification to mark read.
            recipient_user_id: Id of the user the notification must belong
                to — the lookup is scoped by this to prevent one user from
                marking another's notification read.

        Returns:
            The updated ``Notification`` instance.

        Raises:
            NotificationNotFoundException: If no notification with that id
                exists for that recipient.

        """
        query = select(Notification).where(
            Notification.id == notification_id,
            Notification.recipient_user_id == recipient_user_id,
        )
        result = await self._db.execute(query)
        notification = result.scalar_one_or_none()
        if notification is None:
            # WARNING, not silent: either stale client state (a notification
            # that got deleted/reassigned) or someone probing another
            # user's notification ids — worth being able to grep for.
            logger.warning(
                "Notification mark-read failed: not found for recipient",
                extra={
                    "notification_id": str(notification_id),
                    "recipient_user_id": str(recipient_user_id),
                },
            )
            raise NotificationNotFoundException()

        notification.read_at = datetime.now(UTC)
        await self._db.flush()
        return notification

    async def mark_all_read(
        self,
        organization_id: uuid.UUID,
        recipient_user_id: uuid.UUID,
    ) -> int:
        """Mark every unread notification for a recipient in an org as read.

        Args:
            organization_id: Organization the notifications belong to.
            recipient_user_id: User whose unread notifications are marked read.

        Returns:
            The number of rows updated.

        """
        stmt = (
            update(Notification)
            .where(
                Notification.organization_id == organization_id,
                Notification.recipient_user_id == recipient_user_id,
                Notification.read_at.is_(None),
            )
            .values(read_at=datetime.now(UTC))
        )
        result = await self._db.execute(stmt)
        return result.rowcount

    async def mark_read_by_link(
        self,
        organization_id: uuid.UUID,
        recipient_user_id: uuid.UUID,
        link_type: str,
        link_id: uuid.UUID,
    ) -> int:
        """Mark a recipient's unread notifications about one thing (for example one task) as read.

        Used when the person opens that thing directly (not through the notification), so the bell does not
        keep flagging something they have already seen.

        Returns:
            The number of rows updated.
        """
        stmt = (
            update(Notification)
            .where(
                Notification.organization_id == organization_id,
                Notification.recipient_user_id == recipient_user_id,
                Notification.link_type == link_type,
                Notification.link_id == link_id,
                Notification.read_at.is_(None),
            )
            .values(read_at=datetime.now(UTC))
        )
        result = await self._db.execute(stmt)
        return result.rowcount


