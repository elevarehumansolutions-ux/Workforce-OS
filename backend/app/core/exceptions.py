"""Domain exceptions for the Elevare Workforce OS Platform.

All exceptions inherit from ``PlatformError``, which carries the HTTP status
code, machine-readable ``code``, and human-readable ``message`` needed by the
global exception handler to build a consistent ``ErrorResponse``.
"""


class PlatformError(Exception):
    """Base class for all application-level exceptions.

    Attributes:
    ----------
        message: Human-readable description of the error.
        code: Upper-snake-case machine-readable identifier (e.g. ``NOT_FOUND``).
        status_code: HTTP status code to return to the client.
        details: Optional list of field-level error detail objects.

    """

    def __init__(
        self,
        message: str,
        code: str,
        status_code: int,
        details: list | None = None
    ) -> None:
        """Set error attributes and pass the message to base Exception."""
        self.message = message
        self.code = code
        self.status_code = status_code
        # Always a list, never None — ErrorResponse.details is typed
        # list[ErrorDetail] = [], and every PlatformError subclass in this
        # codebase is raised without an explicit `details=`, so `details or
        # None` was crashing the global handler (handle_platform_exception)
        # into a 500 on every single error response it tried to serialise.
        self.details = details or []
        super().__init__(message)


# ---------------------------------------------------------------------------
# Authentication  (HTTP 401 / 403)
# ---------------------------------------------------------------------------


class InvalidCredentialsException(PlatformError):
    """Raised when email/password credentials do not match any account."""

    def __init__(
        self,
        message: str = "Invalid credentials",
        code: str = "INVALID_CREDENTIALS",
        status_code: int = 401,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class RateLimitedException(PlatformError):
    """Raised when one caller has tried something too many times in a short time.

    ``retry_after_seconds`` is sent back in the ``Retry-After`` header.
    """

    def __init__(self, retry_after_seconds: int) -> None:
        """Say in minutes how long to wait."""
        self.retry_after_seconds = retry_after_seconds
        minutes = max(1, (retry_after_seconds + 59) // 60)
        wait = "1 minute" if minutes == 1 else f"{minutes} minutes"
        super().__init__(f"Too many attempts. Wait {wait} and try again.", "RATE_LIMITED", 429)


class ResourceInUseException(PlatformError):
    """Raised when deletion is blocked because the resource is still in use.

    Still actively referenced elsewhere (01_REQUIREMENTS.md §2,
    08_DECISIONS.md 2026-09-07: block, don't cascade — the message carries
    the specific, named reason, not a generic 'cannot delete').
    """

    def __init__(
        self,
        message: str = "Resource is still in use",
        code: str = "RESOURCE_IN_USE",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class TokenExpiredException(PlatformError):
    """Raised when a JWT access or refresh token has passed its expiry time."""

    def __init__(
        self,
        message: str = "Token expired",
        code: str = "TOKEN_EXPIRED",
        status_code: int = 401,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class TokenInvalidException(PlatformError):
    """Raised when a JWT is malformed, has a bad signature, or wrong type."""

    def __init__(
        self,
        message: str = "Token is invalid",
        code: str = "TOKEN_INVALID",
        status_code: int = 401,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class VerificationTokenExpiredException(PlatformError):
    """Raised when a verification or invite token has passed its expiry time."""

    def __init__(
        self,
        message: str = "Verification token has expired",
        code: str = "VERIFICATION_TOKEN_EXPIRED",
        status_code: int = 400,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)



class RevokedTokenException(PlatformError):
    """Raised when a refresh token has already been revoked (used or logged out)."""

    def __init__(
        self,
        message: str = "Token revoked",
        code: str = "TOKEN_REVOKED",
        status_code: int = 401,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class RefreshTokenMissing(PlatformError):
    """Raised when a refresh token is expected but not present in the request."""

    def __init__(
        self,
        message: str = "Refresh token is missing",
        code: str = "REFRESH_TOKEN_MISSING",
        status_code: int = 401,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class AlreadyExistsException(PlatformError):
    """Raised when attempting to create a resource that already exists."""

    def __init__(
        self,
        message: str = "Resource already exists",
        code: str = "ALREADY_EXISTS",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)



class TokenAlreadyUsedException(PlatformError):
    """Raised when a verification or invite token has already been consumed."""

    def __init__(
        self,
        message: str = "Token has already been used",
        code: str = "TOKEN_ALREADY_USED",
        status_code: int = 400,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class EmailVerificationRequiredException(PlatformError):
    """Raised when an account with PENDING_VERIFICATION status tries to use a protected endpoint."""

    def __init__(
        self,
        message: str = "Email verification required",
        code: str = "EMAIL_VERIFICATION_REQUIRED",
        status_code: int = 403,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class AccountSuspendedException(PlatformError):
    """Raised when a SUSPENDED account tries to use a protected endpoint."""

    def __init__(
        self,
        message: str = "Account suspended",
        code: str = "ACCOUNT_SUSPENDED",
        status_code: int = 403,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class AccountBannedException(PlatformError):
    """Raised when a BANNED account tries to use a protected endpoint."""

    def __init__(
        self,
        message: str = "Account banned",
        code: str = "ACCOUNT_BANNED",
        status_code: int = 403,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class AccountDeactivatedException(PlatformError):
    """Raised when a DEACTIVATED account tries to use a protected endpoint."""

    def __init__(
        self,
        message: str = "Account deactivated",
        code: str = "ACCOUNT_DEACTIVATED",
        status_code: int = 403,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class NoActiveMembershipException(PlatformError):
    """Raised at login when every membership the user has is deactivated.

    The user's account itself is fine, but every organization they belong
    to has deactivated their specific membership (08_DECISIONS.md
    2026-09-18: deactivation is per-membership, not a global account lock —
    this is the legitimate, expected outcome of that, not a server error).
    """

    def __init__(
        self,
        message: str = "You have no active organization memberships",
        code: str = "NO_ACTIVE_MEMBERSHIP",
        status_code: int = 403,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class KPIWeightConflictException(PlatformError):
    """Raised when a department/location's KPI weights don't total 100%.

    The caller must always pass an explicit ``message`` with the actual
    computed total (e.g. "...The submitted list totals 90%.") — same
    convention as ResourceInUseException above: the default here is a
    generic fallback that should never actually surface to a client.
    """

    def __init__(
        self,
        message: str = "KPI weights for this department must total 100%.",
        code: str = "KPI_WEIGHT_MISMATCH",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


# ---------------------------------------------------------------------------
# Authorization  (HTTP 403 / 404)
# ---------------------------------------------------------------------------

class UserNotFoundException(PlatformError):
    """Raised when a lookup by user id/email finds no matching row."""

    def __init__(
        self,
        message: str = "User not found",
        code: str = "USER_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class NotificationNotFoundException(PlatformError):
    """Raised when a lookup by notification id finds no matching row.

    This also covers "exists, but belongs to a different user" — same
    reasoning as MembershipNotFoundException: a caller shouldn't be able to
    tell "not yours" apart from "doesn't exist".
    """

    def __init__(
        self,
        message: str = "Notification not found",
        code: str = "NOTIFICATION_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class LocationNotFoundException(PlatformError):
    """Raised when a lookup by location id finds no matching row.

    Also covers "exists, but belongs to a different org" — RLS makes that
    indistinguishable from not existing, same reasoning as
    MembershipNotFoundException.
    """

    def __init__(
        self,
        message: str = "Location not found",
        code: str = "LOCATION_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class DepartmentNotFoundException(PlatformError):
    """Raised when a lookup by department id finds no matching row."""

    def __init__(
        self,
        message: str = "Department not found",
        code: str = "DEPARTMENT_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class PositionNotFoundException(PlatformError):
    """Raised when a lookup by position id finds no matching row."""

    def __init__(
        self,
        message: str = "Position not found",
        code: str = "POSITION_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class EmployeeNotFoundException(PlatformError):
    """Raised when a lookup by employee id finds no matching row."""

    def __init__(
        self,
        message: str = "Employee not found",
        code: str = "EMPLOYEE_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class MembershipNotFoundException(PlatformError):
    """Raised when a lookup by membership id finds no matching row.

    This also covers "exists, but belongs to a different org" — RLS makes
    that case indistinguishable from not existing at all, which is correct:
    a caller shouldn't be able to tell the two apart.
    """

    def __init__(
        self,
        message: str = "Membership not found",
        code: str = "MEMBERSHIP_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class BusinessDNANotFoundException(PlatformError):
    """Raised when the org hasn't created a Business DNA profile yet.

    Also covers "exists, but belongs to a different org" — RLS makes that
    indistinguishable from not existing, same reasoning as
    LocationNotFoundException.
    """

    def __init__(
        self,
        message: str = "Business DNA not found",
        code: str = "BUSINESS_DNA_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class BusinessDNACoreValueNotFoundException(PlatformError):
    """Raised when a lookup by core value id finds no matching row."""

    def __init__(
        self,
        message: str = "Business DNA core value not found",
        code: str = "BUSINESS_DNA_CORE_VALUE_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class OKRNotFoundException(PlatformError):
    """Raised when a lookup by OKR id finds no matching row.

    Also covers "exists, but belongs to a different org" — RLS makes that
    indistinguishable from not existing, same reasoning as
    DepartmentNotFoundException.
    """

    def __init__(
        self,
        message: str = "OKR not found",
        code: str = "OKR_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class KeyResultNotFoundException(PlatformError):
    """Raised when a lookup by key result id finds no matching row."""

    def __init__(
        self,
        message: str = "Key result not found",
        code: str = "KEY_RESULT_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class OrganizationNotFoundException(PlatformError):
    """Raised when a lookup by organization id finds no matching row.

    Also covers "exists, but isn't visible under the current RLS context" —
    indistinguishable from not existing, same reasoning as
    DepartmentNotFoundException.
    """

    def __init__(
        self,
        message: str = "Organization not found",
        code: str = "ORGANIZATION_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class SuggestionNotFoundException(PlatformError):
    """Raised when a lookup by AI suggestion id finds no matching row.

    Also covers "exists, but belongs to a different org" — RLS makes that
    indistinguishable from not existing, same reasoning as
    DepartmentNotFoundException.
    """

    def __init__(
        self,
        message: str = "Suggestion not found",
        code: str = "SUGGESTION_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class SuggestionAlreadyReviewedException(PlatformError):
    """Raised when reviewing a suggestion that is no longer pending.

    Only a pending suggestion can be approved, edited, or rejected. Also
    what the losing reviewer sees when two people act on the same
    suggestion at once (08_DECISIONS.md 2026-09-24).
    """

    def __init__(
        self,
        message: str = "Suggestion has already been reviewed",
        code: str = "SUGGESTION_ALREADY_REVIEWED",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class InternalServerErrorException(PlatformError):
    """Raised when an unexpected error occurs that isn't a known domain failure."""

    def __init__(
        self,
        message: str = "An unexpected error occurred",
        code: str = "INTERNAL_SERVER_ERROR",
        status_code: int = 500,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class PermissionDeniedException(PlatformError):
    """Raised when an authenticated user lacks the required role or ownership."""

    def __init__(
        self,
        message: str = "Permission denied",
        code: str = "PERMISSION_DENIED",
        status_code: int = 403,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


# ---------------------------------------------------------------------------
# Validation  (HTTP 422)
# ---------------------------------------------------------------------------

class ValidationException(PlatformError):
    """Raised for business-rule validation failures (e.g. invalid state transitions)."""

    def __init__(
        self,
        message: str = "Validation failed",
        code: str = "VALIDATION_FAILED",
        status_code: int = 422,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class KPINotFoundException(PlatformError):
    """Raised when a KPI id doesn't match any KPI visible to the caller."""

    def __init__(
        self,
        message: str = "KPI not found",
        code: str = "KPI_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class KPIScorePeriodClosedException(PlatformError):
    """Raised when a score's period has already closed — locked history."""

    def __init__(
        self,
        message: str = "This scoring period has already closed and cannot be edited.",
        code: str = "KPI_SCORE_PERIOD_CLOSED",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class KPITrackedByTasksException(PlatformError):
    """Raised when typing in a value for a KPI whose progress is counted from tasks."""

    def __init__(
        self,
        message: str = (
            "This KPI is counted from completed tasks, so its value can't be typed in. "
            "Change its tracking mode first if you want to enter values by hand."
        ),
        code: str = "KPI_TRACKED_BY_TASKS",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class EmployeeUserAlreadyLinkedException(PlatformError):
    """Raised when a user is already linked to another employee in the org."""

    def __init__(
        self,
        message: str = "This user is already linked to an employee in this organization",
        code: str = "EMPLOYEE_USER_ALREADY_LINKED",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class MembershipDeactivatedException(PlatformError):
    """Raised when linking or inviting a user whose membership in the org is deactivated."""

    def __init__(
        self,
        message: str = "This person's membership is deactivated; reactivate them first",
        code: str = "MEMBERSHIP_DEACTIVATED",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class NoEmployeeProfileException(PlatformError):
    """Raised when a user with no employee record in the org tries to use attendance."""

    def __init__(
        self,
        message: str = (
            "Your account isn't linked to an employee record yet. "
            "Ask your HR administrator to add you as an employee."
        ),
        code: str = "NO_EMPLOYEE_PROFILE",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class NotClockedInException(PlatformError):
    """Raised when clocking out an employee who has no open attendance record."""

    def __init__(
        self,
        message: str = "You're not clocked in, so there is nothing to clock out of.",
        code: str = "NOT_CLOCKED_IN",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class TaskNotFoundException(PlatformError):
    """Raised when a task doesn't exist, or exists but the caller may not see it."""

    def __init__(
        self,
        message: str = "Task not found",
        code: str = "TASK_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class TaskNotOpenException(PlatformError):
    """Raised when changing a task that is already completed or cancelled."""

    def __init__(
        self,
        message: str = "This task is already completed or cancelled and can't be changed",
        code: str = "TASK_NOT_OPEN",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class TaskChangedException(PlatformError):
    """Raised when a task was reassigned by someone else between reading and writing it."""

    def __init__(
        self,
        message: str = "This task was just changed by someone else. Refresh and try again",
        code: str = "TASK_CHANGED",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class TaskAlreadyBlockedException(PlatformError):
    """Raised when blocking a task that is already blocked."""

    def __init__(
        self,
        message: str = "This task is already blocked. Unblock it first",
        code: str = "TASK_ALREADY_BLOCKED",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class TaskNotBlockedException(PlatformError):
    """Raised when unblocking a task that is not blocked."""

    def __init__(
        self,
        message: str = "This task is not blocked",
        code: str = "TASK_NOT_BLOCKED",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class TaskBlockNotFoundException(PlatformError):
    """Raised when a block doesn't exist, or the caller isn't allowed to review it."""

    def __init__(
        self,
        message: str = "Block not found",
        code: str = "TASK_BLOCK_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class TaskBlockAlreadyReviewedException(PlatformError):
    """Raised when approving or rejecting a block that has already been reviewed."""

    def __init__(
        self,
        message: str = "This block has already been reviewed",
        code: str = "TASK_BLOCK_ALREADY_REVIEWED",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class MembershipNotDeactivatedException(PlatformError):
    """Raised when reactivating a membership that is not deactivated."""

    def __init__(
        self,
        message: str = "This membership is not deactivated",
        code: str = "MEMBERSHIP_NOT_DEACTIVATED",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class EmployeeAlreadyHasLoginException(PlatformError):
    """Raised when linking a login to an employee that already has one."""

    def __init__(
        self,
        message: str = "This employee already has a login linked",
        code: str = "EMPLOYEE_ALREADY_HAS_LOGIN",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


# ---------------------------------------------------------------------------
# Workflow  (HTTP 404 / 409)
# ---------------------------------------------------------------------------


class WorkflowTemplateNotFoundException(PlatformError):
    """Raised when a workflow template doesn't exist, was deleted, or is in another organization."""

    def __init__(
        self,
        message: str = "Workflow template not found",
        code: str = "WORKFLOW_TEMPLATE_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class WorkflowStepNotFoundException(PlatformError):
    """Raised when a workflow step doesn't exist, was deleted, or is in another organization."""

    def __init__(
        self,
        message: str = "Workflow step not found",
        code: str = "WORKFLOW_STEP_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class WorkflowInstanceNotFoundException(PlatformError):
    """Raised when a workflow case doesn't exist, or exists but the caller may not see it."""

    def __init__(
        self,
        message: str = "Workflow case not found",
        code: str = "WORKFLOW_INSTANCE_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class WorkflowInstanceNotInProgressException(PlatformError):
    """Raised when changing a case that has already finished or been cancelled."""

    def __init__(
        self,
        message: str = "This case is already completed or cancelled and can't be changed",
        code: str = "WORKFLOW_INSTANCE_NOT_IN_PROGRESS",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class WorkflowTemplateAlreadyArchivedException(PlatformError):
    """Raised when archiving a template that is already archived."""

    def __init__(
        self,
        message: str = "This template is already archived",
        code: str = "WORKFLOW_TEMPLATE_ALREADY_ARCHIVED",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class WorkflowTemplateArchivedException(PlatformError):
    """Raised when starting a case from a template that has been archived."""

    def __init__(
        self,
        message: str = "This template is archived and can't start new cases",
        code: str = "WORKFLOW_TEMPLATE_ARCHIVED",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class WorkflowTemplateNotArchivedException(PlatformError):
    """Raised when unarchiving a template that is not archived."""

    def __init__(
        self,
        message: str = "This template is not archived",
        code: str = "WORKFLOW_TEMPLATE_NOT_ARCHIVED",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class BlueprintItemNotFoundException(PlatformError):
    """Raised when a blueprint item id finds no row (or belongs to another organization)."""

    def __init__(
        self,
        message: str = "Blueprint item not found",
        code: str = "BLUEPRINT_ITEM_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class LastCompanyException(PlatformError):
    """Raised when someone tries to delete the only company they can still enter."""

    def __init__(
        self,
        message: str = "You cannot delete your only company",
        code: str = "LAST_COMPANY",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class CompanyLimitReachedException(PlatformError):
    """Raised when someone who already owns the most companies allowed tries to create another."""

    def __init__(
        self,
        message: str = "You already own the most companies allowed",
        code: str = "COMPANY_LIMIT_REACHED",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class BlueprintActionNotFoundException(PlatformError):
    """Raised when a plan-history entry id finds no row (or it was cleared by a newer change)."""

    def __init__(
        self,
        message: str = "That change is no longer in the history",
        code: str = "BLUEPRINT_ACTION_NOT_FOUND",
        status_code: int = 404,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class BlueprintHistoryBlockedException(PlatformError):
    """Raised when a plan change cannot be undone or redone right now; the message says why."""

    def __init__(
        self,
        message: str = "This change cannot be undone right now",
        code: str = "BLUEPRINT_HISTORY_BLOCKED",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class BlueprintItemAlreadyReviewedException(PlatformError):
    """Raised when reviewing a blueprint item that is no longer pending."""

    def __init__(
        self,
        message: str = "This item has already been reviewed",
        code: str = "BLUEPRINT_ITEM_ALREADY_REVIEWED",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)


class BlueprintParentRejectedException(PlatformError):
    """Raised when an item cannot be applied because the item it depends on was rejected."""

    def __init__(
        self,
        message: str = "The item this depends on was rejected",
        code: str = "BLUEPRINT_PARENT_REJECTED",
        status_code: int = 409,
        details: list | None = None,
    ) -> None:
        """Initialise with platform error defaults."""
        super().__init__(message, code, status_code, details)

