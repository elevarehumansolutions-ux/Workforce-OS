"""The suggestion sums, tested with hand-made person cards. No database: these are plain functions."""

from datetime import UTC, datetime, timedelta

from app.modules.triage.scoring import (
    PersonFacts,
    at_work_points,
    experience_points,
    fairness_points,
    is_urgent,
    punctuality_points,
    rank_people,
    total_points,
    workload_points,
)


def make_person(
    name="Someone",
    is_head=False,
    clocked_in=False,
    open_tasks=0,
    overdue_tasks=0,
    similar_finished=0,
    similar_on_time=0,
    days_since_last_task=None,
):
    # Every test changes only what it is about; the rest stays neutral.
    return PersonFacts(
        employee_id=name,
        name=name,
        is_head=is_head,
        clocked_in=clocked_in,
        open_tasks=open_tasks,
        overdue_tasks=overdue_tasks,
        similar_finished=similar_finished,
        similar_on_time=similar_on_time,
        days_since_last_task=days_since_last_task,
    )


def test_workload_nobody_busy_gets_full_points():
    assert workload_points(make_person(open_tasks=0)) == 45


def test_workload_overdue_counts_twice():
    # 2 open, 1 of them overdue: load 3 of 5, so two fifths of 45 are left.
    assert workload_points(make_person(open_tasks=2, overdue_tasks=1)) == 18


def test_workload_a_full_load_gets_nothing_and_never_below_zero():
    assert workload_points(make_person(open_tasks=5)) == 0
    assert workload_points(make_person(open_tasks=50, overdue_tasks=20)) == 0


def test_at_work_only_when_clocked_in():
    assert at_work_points(make_person(clocked_in=True)) == 10
    assert at_work_points(make_person(clocked_in=False)) == 0


def test_fairness_grows_with_days_and_stops_at_seven():
    assert fairness_points(make_person(days_since_last_task=0)) == 0
    assert fairness_points(make_person(days_since_last_task=7)) == 10
    assert fairness_points(make_person(days_since_last_task=30)) == 10


def test_fairness_new_joiner_gets_middle_marks():
    assert fairness_points(make_person(days_since_last_task=None)) == 5


def test_experience_three_or_more_is_full_points():
    assert experience_points(make_person(similar_finished=0)) == 0
    assert experience_points(make_person(similar_finished=3)) == 20
    assert experience_points(make_person(similar_finished=9)) == 20


def test_punctuality_is_the_share_finished_on_time():
    person = make_person(similar_finished=6, similar_on_time=5)
    assert round(punctuality_points(person), 2) == 12.5


def test_punctuality_with_too_few_tasks_gets_half_points():
    # Two tasks, both late, still gets half: two is too few to call anyone late or punctual.
    assert punctuality_points(make_person(similar_finished=2, similar_on_time=0)) == 7.5
    # And nobody having finished any must not divide by zero.
    assert punctuality_points(make_person(similar_finished=0)) == 7.5


def test_total_without_kpi_or_step_ignores_experience_and_punctuality():
    expert = make_person(similar_finished=6, similar_on_time=6, days_since_last_task=7)
    with_experience = total_points(expert, can_compare_experience=True)
    without = total_points(expert, can_compare_experience=False)
    # 45 workload + 0 at work + 10 fairness, nothing for experience.
    assert without == 55
    assert with_experience == 55 + 20 + 15


def test_the_early_morning_scene_ranks_chidi_before_ada():
    chidi = make_person("Chidi", clocked_in=False, similar_finished=6, similar_on_time=5)
    ada = make_person("Ada", clocked_in=True, open_tasks=4, days_since_last_task=3)
    ranked = rank_people([ada, chidi], can_compare_experience=True)
    assert [pair[0].name for pair in ranked] == ["Chidi", "Ada"]


def test_equal_points_put_staff_before_the_head():
    head = make_person("Head", is_head=True)
    staff = make_person("Staff")
    ranked = rank_people([head, staff], can_compare_experience=True)
    assert [pair[0].name for pair in ranked] == ["Staff", "Head"]


def test_equal_points_put_the_longest_without_a_task_first():
    # 7 days and 20 days both earn the full fairness points, so they tie on points.
    waited_long = make_person("Long", days_since_last_task=20)
    waited_week = make_person("Week", days_since_last_task=7)
    ranked = rank_people([waited_week, waited_long], can_compare_experience=True)
    assert [pair[0].name for pair in ranked] == ["Long", "Week"]


def test_a_new_joiner_does_not_win_a_tie():
    # A new joiner gets 5 fairness points, and so does someone who last had a task 3.5 days ago: a tie on points.
    never = make_person("Never", days_since_last_task=None, open_tasks=0)
    same_points = make_person("Same", days_since_last_task=3.5, open_tasks=0)
    assert total_points(never, True) == total_points(same_points, True)
    ranked = rank_people([never, same_points], can_compare_experience=True)
    assert [pair[0].name for pair in ranked] == ["Same", "Never"]


def _names(people, urgent=False):
    return [pair[0].name for pair in rank_people(people, can_compare_experience=False, urgent=urgent)]


def test_urgent_means_due_within_24_hours_or_already_past():
    now = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)
    assert is_urgent(now + timedelta(hours=2), now) is True
    assert is_urgent(now + timedelta(hours=24), now) is True
    assert is_urgent(now - timedelta(days=1), now) is True
    assert is_urgent(now + timedelta(hours=25), now) is False
    assert is_urgent(None, now) is False


def test_not_urgent_free_staff_who_is_away_comes_before_the_head_who_is_in():
    ada = make_person("Ada", is_head=True, clocked_in=True, open_tasks=2)
    ben = make_person("Ben")
    assert _names([ada, ben]) == ["Ben", "Ada"]


def test_urgent_the_head_who_is_in_comes_before_staff_who_are_away():
    ada = make_person("Ada", is_head=True, clocked_in=True, open_tasks=2)
    ben = make_person("Ben")
    assert _names([ada, ben], urgent=True) == ["Ada", "Ben"]


def test_urgent_busy_staff_with_room_who_is_in_comes_first():
    ada = make_person("Ada", is_head=True, clocked_in=True, open_tasks=2)
    ben = make_person("Ben")
    chidi = make_person("Chidi", clocked_in=True, open_tasks=4)
    assert _names([ada, ben, chidi], urgent=True) == ["Chidi", "Ada", "Ben"]


def test_when_the_staff_are_full_the_head_comes_first_and_the_lightest_full_person_next():
    ada = make_person("Ada", is_head=True, clocked_in=True)
    heavy = make_person("Heavy", clocked_in=True, open_tasks=20)
    full = make_person("Full", open_tasks=4, overdue_tasks=1)
    assert _names([heavy, full, ada]) == ["Ada", "Full", "Heavy"]


def test_the_live_finding_a_head_with_two_tasks_does_not_stay_ahead_of_free_staff():
    # To-do 89: only the head was clocked in and stayed first until holding about six tasks.
    head = make_person("Head", is_head=True, clocked_in=True, open_tasks=2, days_since_last_task=0)
    others = [make_person("A"), make_person("B"), make_person("C"), make_person("D")]
    assert "Head" not in _names([head] + others)[:3]
