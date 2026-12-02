"""Every number the suggestion ranking uses, in one place, so tuning it never means hunting through code.

The five weights add up to 100. See docs/18_SUGGESTED_OWNERS_DESIGN.md for the reasons behind each.
"""

# How many points each factor can give at most.
WORKLOAD_POINTS = 30
AT_WORK_POINTS = 25
EXPERIENCE_POINTS = 20
PUNCTUALITY_POINTS = 15
FAIRNESS_POINTS = 10

# Workload: this many open tasks (overdue ones count twice) and the person gets no workload points at all.
WORKLOAD_FULL_LOAD = 10

# Experience: finished tasks of the same KPI / workflow step, looked at over this many days (one scoring quarter).
EXPERIENCE_DAYS = 90
# This many such tasks give full experience points. It is also the least needed to judge punctuality.
EXPERIENCE_FULL_TASKS = 3

# Fairness: this many days since a task was last given to the person gives full points.
FAIRNESS_FULL_DAYS = 7

# How many people are suggested.
MAX_SUGGESTIONS = 3
