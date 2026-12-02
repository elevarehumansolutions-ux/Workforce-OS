"""The suggestion sums, tested with hand-made person cards. No database: these are plain functions."""

from app.modules.triage.scoring import (
    PersonFacts,
    at_work_points,
    experience_points,
    fairness_points,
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
    assert workload_points(make_person(open_tasks=0)) == 30


def test_workload_overdue_counts_twice():
    # 2 open, 1 of them overdue: load 3, so 30 x 0.7.
    assert workload_points(make_person(open_tasks=2, overdue_tasks=1)) == 21


def test_workload_ten_or_more_gets_nothing_and_never_below_zero():
    assert workload_points(make_person(open_tasks=10)) == 0
    assert workload_points(make_person(open_tasks=50, overdue_tasks=20)) == 0


def test_at_work_only_when_clocked_in():
    assert at_work_points(make_person(clocked_in=True)) == 25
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
    # 30 workload + 0 at work + 10 fairness, nothing for experience.
    assert without == 40
    assert with_experience == 40 + 20 + 15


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
