"""The sentences shown beside each suggested person. Plain functions with no database.

The manager reads these instead of a score, so every sentence says a fact in everyday words.
"""

from .weights import EXPERIENCE_DAYS, EXPERIENCE_FULL_TASKS


def count_tasks(number):
    """'1 task', '3 tasks'."""
    if number == 1:
        return "1 task"
    return str(number) + " tasks"


def attendance_reason(person):
    if person.clocked_in:
        return "Clocked in"
    return "Not clocked in yet"


def workload_reason(person):
    if person.open_tasks == 0:
        return "No open tasks"
    text = str(person.open_tasks) + " open task"
    if person.open_tasks != 1:
        text = text + "s"
    if person.overdue_tasks > 0:
        text = text + ", " + str(person.overdue_tasks) + " overdue"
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


def head_reason(person):
    if person.is_head:
        return "Heads the department"
    return None


def reasons_for(person, can_compare_experience):
    """All the sentences for one person, in the order a manager reads them: at work, busy, experience, fairness."""
    reasons = [attendance_reason(person), workload_reason(person)]
    if can_compare_experience:
        reasons.append(experience_reason(person))
    reasons.append(fairness_reason(person))
    head = head_reason(person)
    if head is not None:
        reasons.append(head)
    return reasons


def notes_for(people, can_compare_experience):
    """Sentences about the whole list, for when the suggestion rests on little or is the only choice."""
    if len(people) == 0:
        return ["Nobody in this department can take this task: no active person with a login works there."]

    notes = []
    if len(people) == 1:
        notes.append("This is the only person in the department who can take this task.")
    if not any(person.clocked_in for person in people):
        notes.append("Nobody in this department has clocked in yet.")
    if not can_compare_experience:
        notes.append("This task has no KPI or workflow step, so past experience is not counted.")
    elif not any(person.similar_finished > 0 for person in people):
        notes.append("Based on clock-in and workload only: nobody has finished a similar task yet.")
    return notes
