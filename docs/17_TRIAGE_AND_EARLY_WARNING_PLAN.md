# Build plan: suggested owners, early warning, one-person risk, morning briefing

Status: **PLAN, nothing built** (written 2026-12-01). Source: Emmanuel's answers of 2026-12-01 (to-do 83).

## The goal in one scene
A task lands in Dispatch with no owner. The manager sees three names, best first, each with reasons ("clocked in
at 8:05, 2 open tasks, did this 6 times, 5 on time") and picks one. Later the system sees that a client job will
probably be late, says what it is worth, and offers to move the slow step to someone free. Each morning each
person sees what needs them, with a button beside each item.

## Order of work

| # | Slice | Size | Needs |
|---|---|---|---|
| 0 | Safety first: login limits, backup check, finish live testing | Small | nothing |
| 1 | Suggested owners (when unowned, and while creating) | Medium | 0 |
| 2 | Stuck work: suggest a new owner | Medium | 1 |
| 3 | Automatic assignment of declared simple work | Medium | 1, proven in use |
| 4 | Early warning with a rescue | Large | 1, 2 |
| 5 | One-person risk | Small | 1 |
| 6 | Morning briefing ("Today") | Medium | 2, 4 |
| 7 | AI reads the task's wording; drafts a workflow from a description | Large | 1 |

Each slice is its own branch and pull request, with tests, docs, screen changes and a live check.
No AI model is needed for slices 1 to 6: they are rules, so they are instant, free and explainable.

## Slice 0: safety first
- Limit repeated attempts on login, refresh, password reset and invite acceptance (nothing limits them today).
- Confirm database backups run on the server **and that one restores**.
- Finish `15_LIVE_TEST_PLAN.md`: Stage 12, the rest of Stage 11 (phone width), Stage 7 steps 9 and 11.

## Slice 1: suggested owners
**Where:** "Needs an owner", the inline Assign, Assign task, and the workflow "needs an owner" notice. Top three,
with reasons; the manager always chooses. The full people list stays available.

**Who may be listed (hard rules, checked first):** active employee, in the task's department, has a login. Anyone
who may not be assigned today is never suggested.

**How they are ranked (starting weights, kept in one file so they can be tuned):**

| Factor | Weight | From |
|---|---|---|
| At work today (clocked in) | 25 | attendance |
| Workload: open, overdue and due-soon tasks (fewer is better) | 30 | tasks |
| Experience: finished tasks with the same KPI or workflow step | 20 | tasks |
| Punctuality on those (needs 3 or more, else average) | 15 | tasks |
| Time since last given a task (fairness) | 10 | tasks |
| Department head | ranked after staff on equal points | organization |

Edge cases: nobody clocked in yet (still suggest, say so); a new joiner (average, not last); equal points
(longest since a task first); one eligible person (show them and say they are the only one); none (say why).
Suggestions are worked out when asked, never stored.

**Server:** new module `triage/` that only reads. `GET /triage/suggestions?department_id&kpi_id&due_at&task_id`,
for the people who may assign in that department. Reading other modules needs small read helpers in the tasks,
attendance and organization modules: **each is named and agreed before it is added** (`CLAUDE.md`).
**Tests:** every hard rule, each factor alone, the edge cases, another company's data never appears.

## Slice 2: stuck work
A task is **stuck** when: its owner has not clocked in and it is due today; it is overdue; it has been blocked
longer than one working day; its owner was offboarded or moved department.
- The 10-minute scan notices it and tells the head **once per task per reason**.
- The task page and the notice show "Suggested new owner" with reasons. **Nothing moves by itself.**
- Reassigning already requires a future deadline; the suggestion carries one to confirm.

## Slice 3: automatic assignment
- **A person declares what is simple:** a switch on a KPI and on a workflow step, **off by default**.
- Only when someone is eligible **and clocked in**; otherwise it waits in "Needs an owner" as today.
- Marked "Assigned automatically", the person and head notified, audit entry with the reasons, one-click reassign.
- Spread: the fairness factor counts double, and one person gets no second automatic task while another eligible
  person has none that day.
- Needs a database change (the switches and the mark).

## Slice 4: early warning with a rescue
Today a case shows **At risk** only after a deadline has passed. This warns **before**.
- For each open case with a money figure: time needed = the usual time this step took before (3 or more past
  runs; otherwise its turnaround), plus the owner's other tasks due first. If that passes the deadline, the case
  is **Likely late**.
- The warning names the case, its value, the step, the owner and why, and offers the best other owner (slice 1).
- Shown to the head, HR and executives; announced once; cleared when the risk goes.
- Honest wording: "likely", with the reason. With little history it says it is based on the planned turnaround.
- Check afterwards: record warned cases and whether they were late, so the rule can be judged.

## Slice 5: one-person risk
A report for HR and executives:
- critical roles held by exactly one person, or by nobody;
- workflow steps only one person can do;
- the open case value that passes through each.
Each line links to the role or person. No new data needed.

## Slice 6: morning briefing
A "Today" page, first thing after sign-in, showing only what needs this person:
| Role | Items |
|---|---|
| Employee | tasks due today and overdue, blocked tasks, clock-in |
| Head | unowned work, stuck work, approvals waiting, likely-late cases |
| HR / executive | likely-late cases and value, one-person risks, departments without a head or KPI weights |
Each item has its action button. A morning email comes later, only if wanted.

## Slice 7: AI, once the rules are trusted
- Match a new task's wording to people's past tasks, as one more factor, with the reason shown.
- "Describe the process" drafts a workflow for review (friction log A8).
Both use the existing AI helper and are recorded as usage. Decide after slices 1 to 4 are in use.

## What this cannot do
- **Leave is unknown** (leave management is outside this product's first phase): "available" means clocked in.
- **Skills are unknown:** experience comes only from past tasks.
- A new company has little history, so early suggestions rest mostly on attendance and workload.
- Suggestions touch scores and fairness: reasons are visible to those who assign, and the weights are written down.

## To confirm before building
| Question | Recommendation |
|---|---|
| A person declares what is simple, off by default? | Yes |
| Start with slice 0, then 1? | Yes |
| Are the starting weights sensible? | Start with them; tune after two weeks of use |
| Is a workday the right "blocked too long" limit? | Yes |
