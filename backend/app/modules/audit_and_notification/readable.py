"""Turn an audit row's stored ``changes`` into words an HR officer can read.

The row keeps ids and column names ("position_id": "1246...") because they never go stale. Reading
it, they become "Role: Sales Rep (Sales) → Writer (Marketing)". Pure functions only: the names for
the ids are looked up by the repository and passed in, so everything here is easy to test.
"""
import uuid

# Fields whose value is an id, and what kind of thing it points at.
ID_FIELDS = {
    "position_id": "position",
    "reports_to_position_id": "position",
    "department_id": "department",
    "location_id": "location",
    "kpi_id": "kpi",
    "task_id": "task",
    "workflow_template_id": "workflow_template",
    "employee_id": "employee",
    "manager_id": "employee",
    "head_employee_id": "employee",
    "assigned_to_employee_id": "employee",
    "user_id": "user",
    "closed_by": "user",
}

# Labels for fields whose column name does not read well. Any other field is its name in words.
LABELS = {
    "position_id": "Role",
    "reports_to_position_id": "Reports to",
    "department_id": "Department",
    "location_id": "Location",
    "kpi_id": "KPI",
    "task_id": "Task",
    "workflow_template_id": "Workflow",
    "employee_id": "Person",
    "manager_id": "Manager",
    "head_employee_id": "Department head",
    "assigned_to_employee_id": "Assigned to",
    "user_id": "Login",
    "due_at": "Deadline",
    "actual_value": "Result",
    "score_percentage": "Score (%)",
    "is_critical": "Critical",
    "granted_seconds": "Extra time given",
    "estimated_seconds": "Extra time asked for",
    "approved_blocked_seconds": "Extra time",
    "fiscal_year_start_month": "Financial year starts in month",
}

# Bookkeeping the reader does not care about.
HIDDEN_FIELDS = ["id", "organization_id", "created_at", "updated_at", "deleted_at", "archived_at"]


def _as_id(value) -> uuid.UUID | None:
    """The value as an id, or None when it is not one."""
    if not isinstance(value, str):
        return None
    try:
        return uuid.UUID(value)
    except ValueError:
        return None


def _side(changes: dict | None, name: str) -> dict:
    """The "old" or "new" snapshot of a row's changes, or an empty one."""
    if not isinstance(changes, dict) or not isinstance(changes.get(name), dict):
        return {}
    return changes[name]


def collect_ids(all_changes: list[dict | None]) -> dict[str, list[uuid.UUID]]:
    """{kind: ids} for every id mentioned in these rows' changes."""
    wanted: dict[str, list[uuid.UUID]] = {}
    for changes in all_changes:
        for side in ("old", "new"):
            for field, value in _side(changes, side).items():
                found = _as_id(value)
                if field in ID_FIELDS and found is not None:
                    ids = wanted.setdefault(ID_FIELDS[field], [])
                    if found not in ids:
                        ids.append(found)
    return wanted


def _duration(seconds: int) -> str:
    """5400 -> "1 hour 30 minutes"."""
    hours, minutes = divmod(int(seconds) // 60, 60)
    parts = []
    if hours:
        parts.append(f"{hours} hour" + ("" if hours == 1 else "s"))
    if minutes or not hours:
        parts.append(f"{minutes} minute" + ("" if minutes == 1 else "s"))
    return " ".join(parts)


def value_in_words(field: str, value, names: dict[uuid.UUID, str]) -> str | None:
    """One stored value as a reader would say it, or None when it cannot be shown sensibly."""
    if value is None or value == "" or value == []:
        return "Nobody" if ID_FIELDS.get(field) in ("employee", "user") else "None"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    found = _as_id(value)
    if found is not None:
        # Never show a raw id: a name that cannot be found is said to be so.
        return names.get(found, "(no longer available)") if field in ID_FIELDS else None
    if field.endswith("_seconds") and isinstance(value, (int, float)):
        return _duration(value)
    if isinstance(value, list):
        # Lists of plain words (working days, say) read fine; lists of records or ids do not.
        if all(isinstance(item, (str, int)) and _as_id(item) is None for item in value):
            return ", ".join(str(item) for item in value)
        return None
    if isinstance(value, dict):
        return None
    if field in ("status", "role", "review_status", "employment_type", "criticality_type", "risk_level"):
        text = str(value).replace("_", " ")
        return text[:1].upper() + text[1:]
    return str(value)


def _label(field: str) -> str:
    if field in LABELS:
        return LABELS[field]
    return field.replace("_", " ").capitalize()


def describe_changes(changes: dict | None, names: dict[uuid.UUID, str]) -> list[dict]:
    """The lines under "Show what changed": [{label, before, after, is_time}].

    ``before`` is None for something newly set. Times are passed on as stored (``is_time``) so the
    screen can show them in the reader's own timezone. A deletion gets no lines: the sentence
    above already says what was removed.
    """
    old = _side(changes, "old")
    new = _side(changes, "new")
    lines = []
    for field, value in new.items():
        if field in HIDDEN_FIELDS or (field in old and old[field] == value):
            continue
        if not old and value in (None, "", []):
            continue  # creating something: leave out what was left empty
        after = value_in_words(field, value, names)
        if after is None:
            continue
        before = value_in_words(field, old[field], names) if field in old else None
        is_time = field.endswith("_at")
        lines.append({"label": _label(field), "before": before, "after": after, "is_time": is_time})
    reason = changes.get("reason") if isinstance(changes, dict) else None
    if isinstance(reason, str) and reason:
        lines.append({"label": "Why", "before": None, "after": reason, "is_time": False})
    return lines


def headline(
    action: str, entity_type: str, changes: dict | None, subject: str | None, names: dict[uuid.UUID, str]
) -> str | None:
    """A sentence (without the actor) for changes that "updated X" would hide, else None."""
    old = _side(changes, "old")
    new = _side(changes, "new")

    def changed(field: str) -> bool:
        return field in old and field in new and old[field] != new[field]

    def named(field: str, side: dict) -> str:
        return value_in_words(field, side.get(field), names) or "(no longer available)"

    if subject is None:
        return None
    if entity_type == "employee" and changed("position_id"):
        return f"moved employee {subject} to {named('position_id', new)}"
    if entity_type == "position" and changed("department_id"):
        return f"moved the role {subject} to {named('department_id', new)}"
    if entity_type == "department" and changed("head_employee_id"):
        if new["head_employee_id"] is None:
            return f"removed {named('head_employee_id', old)} as head of {subject}"
        return f"made {named('head_employee_id', new)} the head of {subject}"
    if entity_type == "task" and action == "reassign":
        if changed("assigned_to_employee_id"):
            return (
                f"reassigned task {subject} from {named('assigned_to_employee_id', old)} "
                f"to {named('assigned_to_employee_id', new)}"
            )
        return f"set a new deadline on task {subject}"
    return None
