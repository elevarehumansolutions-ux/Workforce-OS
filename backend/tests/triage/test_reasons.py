"""The sentences shown to the manager. Exact wording is tested on purpose: a manager reads these."""

from app.modules.triage.reasons import head_is_backup, notes_for, reasons_for
from tests.triage.test_scoring import make_person


def test_chidi_reads_like_the_design_scene():
    chidi = make_person("Chidi", clocked_in=False, open_tasks=0, similar_finished=6, similar_on_time=5,
                        days_since_last_task=9)

    assert reasons_for(chidi, can_compare_experience=True) == [
        "Not clocked in (the task is not due soon)",
        "No open tasks",
        "Finished 6 tasks like this in the last 90 days, 5 on time",
        "Was last given a task 9 days ago",
    ]


def test_bola_with_an_overdue_task_and_few_similar_tasks():
    bola = make_person("Bola", clocked_in=True, open_tasks=2, overdue_tasks=1, similar_finished=2,
                       similar_on_time=0, days_since_last_task=1)

    assert reasons_for(bola, can_compare_experience=True) == [
        "Clocked in",
        "2 open tasks, 1 overdue",
        "Finished 2 tasks like this in the last 90 days (too few to judge punctuality)",
        "Was last given a task yesterday",
    ]


def test_one_open_task_is_singular_and_a_new_joiner_is_named_as_such():
    person = make_person(clocked_in=True, open_tasks=1, days_since_last_task=None)

    reasons = reasons_for(person, can_compare_experience=True)

    assert reasons[1] == "1 open task"
    assert reasons[2] == "Has not finished a similar task in the last 90 days"
    assert reasons[3] == "Has not been given a task yet"


def test_no_experience_sentence_when_there_was_nothing_to_compare():
    reasons = reasons_for(make_person(clocked_in=True, days_since_last_task=0), can_compare_experience=False)

    assert reasons == ["Clocked in", "No open tasks", "Was given a task today"]


def test_the_head_is_named_last():
    head = make_person(is_head=True, days_since_last_task=3)

    assert reasons_for(head, can_compare_experience=False)[-1] == "Heads the department"


def test_note_when_nobody_can_take_it():
    assert notes_for([], can_compare_experience=True) == [
        "Nobody in this department can take this task: no active person with a login works there."
    ]


def test_note_when_one_person_only():
    notes = notes_for([make_person(clocked_in=True, similar_finished=1)], can_compare_experience=True)

    assert notes == ["This is the only person in the department who can take this task."]


def test_note_when_nobody_has_clocked_in():
    notes = notes_for([make_person(similar_finished=1), make_person(similar_finished=1)], True)

    assert notes == ["Nobody in this department has clocked in yet."]


def test_note_when_there_is_no_kpi_or_step():
    people = [make_person(clocked_in=True), make_person(clocked_in=True)]

    assert notes_for(people, can_compare_experience=False) == [
        "This task has no KPI or workflow step, so past experience is not counted."
    ]


def test_note_for_a_company_with_no_history():
    people = [make_person(clocked_in=True), make_person(clocked_in=True)]

    assert notes_for(people, can_compare_experience=True) == [
        "Based on clock-in and workload only: nobody has finished a similar task yet."
    ]


def test_no_note_when_everything_is_normal():
    people = [make_person(clocked_in=True, similar_finished=4), make_person(clocked_in=False)]

    assert notes_for(people, can_compare_experience=True) == []


def test_urgent_task_says_why_clocked_in_people_come_first():
    people = [make_person(clocked_in=True, similar_finished=4), make_person()]

    assert notes_for(people, True, urgent=True) == [
        "This task is due within 24 hours, so people who are clocked in come first."
    ]
    assert reasons_for(people[1], False, urgent=True)[0] == "Not clocked in, and the task is due soon"


def test_a_full_load_is_said_on_the_card():
    reasons = reasons_for(make_person(clocked_in=True, open_tasks=4, overdue_tasks=1), False)

    assert reasons[1] == "4 open tasks, 1 overdue (already a full load)"


def test_the_head_is_the_backup_only_when_no_colleague_is_ready():
    head = make_person("Head", is_head=True, clocked_in=True)
    full = make_person("Full", open_tasks=5)
    free = make_person("Free")

    assert head_is_backup([head, full], urgent=False) is True
    assert head_is_backup([head, full, free], urgent=False) is False
    # Free but away: ready for a task due next week, not for one due today.
    assert head_is_backup([head, free], urgent=True) is True
    assert head_is_backup([head], urgent=False) is False
    assert reasons_for(head, False, backup=True)[-1] == (
        "Heads the department; suggested as backup because no colleague is ready"
    )
