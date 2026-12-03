"""The sentences shown beside each suggested person. Plain functions with no database.

The manager reads these instead of a score, so every sentence says a fact in everyday words.
"""

from .scoring import STAFF_READY, group_of, is_full
from .weights import EXPERIENCE_DAYS, EXPERIENCE_FULL_TASKS, URGENT_HOURS


def count_tasks(number):
    """'1 task', '3 tasks'."""
    if number == 1:
        return "1 task"
    return str(number) + " tasks"


def attendance_reason(person, urgent):
    if person.clocked_in:
        return "Clocked in"
    if urgent:
        return "Not clocked in, and the task is due soon"
    return "Not clocked in (the task is not due soon)"


def workload_reason(person):
    if person.open_tasks == 0:
        return "No open tasks"
    text = str(person.open_tasks) + " open task"
    if person.open_tasks != 1:
        text = text + "s"
    if person.overdue_tasks > 0:
        text = text + ", " + str(person.overdue_tasks) + " overdue"
    if is_full(person):
        text = text + " (already a full load)"
    return text


def experience_reason(person):
    """What they have finished that is similar (same KPI or workflow step) in the last 90 days."""
    window = "in the last " + str(EXPERIENCE_DAYS) + " days"
    if person.similar_finished == 0:
        return "Has not finished a similar task " + window
    text = "Finished " + count_tasks(person.similar_finished) + " like this " + window
    if person.similar_finished < EXPERIENCE_FULL_TASKS:
        # Too few to call anyone punctual or late, so the sentence does not try.
        return text + " (too few to judge punctuality)"
    return text + ", " + str(person.similar_on_time) + " on time"


def fairness_reason(person):
    days = person.days_since_last_task
    if days is None:
        return "Has not been given a task yet"
    if days == 0:
        return "Was given a task today"
    if days == 1:
        return "Was last given a task yesterday"
    return "Was last given a task " + str(days) + " days ago"


def head_is_backup(people, urgent):
    """True when the department has staff, but none of them is ready for this task (all full, or away when
    it is urgent). Only then is the head put forward ahead of them, and the card says so."""
    staff = []
    for person in people:
        if not person.is_head:
            staff.append(person)
    if len(staff) == 0:
        return False
    for person in staff:
        if group_of(person, urgent) == STAFF_READY:
            return False
    return True


def head_reason(person, urgent, backup):
    if not person.is_head:
        return None
    # A head who is full or away is not anyone's backup, so the extra words are left out.
    if backup and not is_full(person) and (person.clocked_in or not urgent):
        return "Heads the department; suggested as backup because no colleague is ready"
    return "Heads the department"


def reasons_for(person, can_compare_experience, urgent=False, backup=False):
    """All the sentences for one person, in the order a manager reads them: at work, busy, experience, fairness."""
    reasons = [attendance_reason(person, urgent), workload_reason(person)]
    if can_compare_experience:
        reasons.append(experience_reason(person))
    reasons.append(fairness_reason(person))
    head = head_reason(person, urgent, backup)
    if head is not None:
        reasons.append(head)
    return reasons


def notes_for(people, can_compare_experience, urgent=False):
    """Sentences about the whole list, for when the suggestion rests on little or is the only choice."""
    if len(people) == 0:
        return ["Nobody in this department can take this task: no active person with a login works there."]

    notes = []
    if len(people) == 1:
        notes.append("This is the only person in the department who can take this task.")
    if not any(person.clocked_in for person in people):
        notes.append("Nobody in this department has clocked in yet.")
    elif urgent:
        notes.append("This task is due within " + str(URGENT_HOURS) + " hours, so people who are clocked in come first.")
    if not can_compare_experience:
        notes.append("This task has no KPI or workflow step, so past experience is not counted.")
    elif not any(person.similar_finished > 0 for person in people):
        notes.append("Based on clock-in and workload only: nobody has finished a similar task yet.")
    return notes
