"""Every number the suggestion ranking uses, in one place, so tuning it never means hunting through code.

The five weights add up to 100. See docs/18_SUGGESTED_OWNERS_DESIGN.md for the reasons behind each.
"""

# People are first put into groups (is there room, is the task urgent, are they the head); these points only
# order the people inside a group. So no amount of points lets a full person pass someone with room.

# How many points each factor can give at most.
WORKLOAD_POINTS = 45
AT_WORK_POINTS = 10
EXPERIENCE_POINTS = 20
PUNCTUALITY_POINTS = 15
FAIRNESS_POINTS = 10

# A load of this much (open tasks, overdue ones counted twice) means the person is full.
WORKLOAD_FULL_LOAD = 5

# A task due within this many hours is urgent: people who are clocked in come first.
URGENT_HOURS = 24

# Experience: finished tasks of the same KPI / workflow step, looked at over this many days (one scoring quarter).
EXPERIENCE_DAYS = 90
# This many such tasks give full experience points. It is also the least needed to judge punctuality.
EXPERIENCE_FULL_TASKS = 3

# Fairness: this many days since a task was last given to the person gives full points.
FAIRNESS_FULL_DAYS = 7

# How many people are suggested.
MAX_SUGGESTIONS = 3
