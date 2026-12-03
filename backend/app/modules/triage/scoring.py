"""Works out how well each person fits a task. Plain functions with no database: they are given the facts.

The repository (a later block) collects the facts; this file only does the sums, so it is easy to read and test.
"""

from datetime import timedelta

from .weights import (
    AT_WORK_POINTS,
    EXPERIENCE_FULL_TASKS,
    EXPERIENCE_POINTS,
    FAIRNESS_FULL_DAYS,
    FAIRNESS_POINTS,
    PUNCTUALITY_POINTS,
    URGENT_HOURS,
    WORKLOAD_FULL_LOAD,
    WORKLOAD_POINTS,
)


class PersonFacts:
    """What we know about one possible owner, at the moment of asking."""

    def __init__(
        self,
        employee_id,
        name,
        is_head,
        clocked_in,
        open_tasks,
        overdue_tasks,
        similar_finished,
        similar_on_time,
        days_since_last_task,
        position_title=None,
        clocked_in_at=None,
    ):
        self.employee_id = employee_id
        self.name = name
        self.is_head = is_head
        # True when they have an open attendance record right now.
        self.clocked_in = clocked_in
        # Open tasks assigned to them, and how many of those are already overdue.
        self.open_tasks = open_tasks
        self.overdue_tasks = overdue_tasks
        # Tasks they finished in the last 90 days with the same KPI (or workflow step), and how many were on time.
        self.similar_finished = similar_finished
        self.similar_on_time = similar_on_time
        # Days since a task was last given to them; None means never.
        self.days_since_last_task = days_since_last_task
        # Not used in the sums: carried along so the answer can show them.
        self.position_title = position_title
        self.clocked_in_at = clocked_in_at


# The groups, best first. Everyone in a lower number comes before everyone in a higher one.
STAFF_READY = 1
HEAD_READY = 2
STAFF_AWAY = 3  # only for urgent tasks: has room but is not clocked in
HEAD_AWAY = 4
FULL = 5


def load_of(person):
    """How much they are carrying. An overdue task is already in the open count, so it ends up counted twice."""
    return person.open_tasks + person.overdue_tasks


def is_full(person):
    return load_of(person) >= WORKLOAD_FULL_LOAD


def is_urgent(due_at, now):
    """Due within the next 24 hours, or already past. A task with no deadline is not urgent."""
    if due_at is None:
        return False
    return due_at - now <= timedelta(hours=URGENT_HOURS)


def group_of(person, urgent):
    """Which group the person is in. Being clocked in only matters here when the task is urgent."""
    if is_full(person):
        return FULL
    if urgent and not person.clocked_in:
        if person.is_head:
            return HEAD_AWAY
        return STAFF_AWAY
    if person.is_head:
        return HEAD_READY
    return STAFF_READY


def workload_points(person):
    """Fewer open tasks is better; a full load earns nothing."""
    load = load_of(person)
    if load > WORKLOAD_FULL_LOAD:
        load = WORKLOAD_FULL_LOAD
    share_free = 1 - load / WORKLOAD_FULL_LOAD
    return WORKLOAD_POINTS * share_free


def at_work_points(person):
    """Clocked in right now is full points; not clocked in is none."""
    if person.clocked_in:
        return AT_WORK_POINTS
    return 0


def fairness_points(person):
    """The longer since they were last given a task, the more points, so work is shared out."""
    if person.days_since_last_task is None:
        # Never given one (a new joiner): middle marks, so they are neither first nor last for that reason alone.
        return FAIRNESS_POINTS / 2
    days = person.days_since_last_task
    if days > FAIRNESS_FULL_DAYS:
        days = FAIRNESS_FULL_DAYS
    return FAIRNESS_POINTS * days / FAIRNESS_FULL_DAYS


def experience_points(person):
    """Finished tasks of the same KPI or workflow step; three or more is full points."""
    finished = person.similar_finished
    if finished > EXPERIENCE_FULL_TASKS:
        finished = EXPERIENCE_FULL_TASKS
    return EXPERIENCE_POINTS * finished / EXPERIENCE_FULL_TASKS


def punctuality_points(person):
    """The share of those tasks finished by their deadline. Too few to judge gets half points."""
    if person.similar_finished < EXPERIENCE_FULL_TASKS:
        return PUNCTUALITY_POINTS / 2
    share_on_time = person.similar_on_time / person.similar_finished
    return PUNCTUALITY_POINTS * share_on_time


def total_points(person, can_compare_experience):
    """All five factors added up.

    can_compare_experience is False when the task has neither a KPI nor a workflow step: there is nothing to
    compare past work with, so experience and punctuality give nobody any points (it stays fair to everyone).
    """
    points = workload_points(person) + at_work_points(person) + fairness_points(person)
    if can_compare_experience:
        points = points + experience_points(person) + punctuality_points(person)
    return points


def rank_people(people, can_compare_experience, urgent=False):
    """Best fit first. Returns a list of (person, points) pairs, all of them (the caller keeps the top few).

    Order: group first (see group_of), then, among full people, the lightest load, then points. On equal points:
    staff before the department head, then whoever has gone the longest without a task.
    """
    scored = []
    for person in people:
        scored.append((person, total_points(person, can_compare_experience)))

    def sort_key(pair):
        person = pair[0]
        points = pair[1]
        head_last = 1 if person.is_head else 0
        # A person never given a task counts as 0 days here, so a new joiner does not jump ahead on a tie.
        days = person.days_since_last_task if person.days_since_last_task is not None else 0
        group = group_of(person, urgent)
        # All full people earn 0 workload points, so their loads are compared here (5 tasks beats 20).
        full_load = load_of(person) if group == FULL else 0
        return (group, full_load, -points, head_last, -days)

    return sorted(scored, key=sort_key)
