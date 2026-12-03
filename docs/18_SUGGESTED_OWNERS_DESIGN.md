# Design: suggested owners (slice 1 of `17_TRIAGE_AND_EARLY_WARNING_PLAN.md`)

Status: **DESIGN FOR REVIEW, nothing built** (written 2026-12-02). Emmanuel's answers of 2026-12-02 are built in.

## The scene
Tunde (head of Dispatch) opens "Needs an owner" and sees a task with nobody on it. Under it is a box:

> **Suggested owners**
> 1. **Chidi Okafor** (Dispatcher). Not clocked in yet. No open tasks. Finished 6 like this, 5 on time.
> 2. **Ada Eze** (Dispatcher). Clocked in at 08:05. 4 open tasks. Never did this kind of task.
> 3. **Bola Ade** (Dispatcher). Clocked in at 07:58. 2 open tasks, 1 overdue. Finished 2 like this (too few to judge punctuality).

He clicks a name, which fills the "Assign to" box. He still presses Assign himself. The same box appears in the
Assign task form while he creates a task.

## Decisions already made (Emmanuel, 2026-12-02)
- Someone not clocked in is **shown, with a visible label**, not hidden.
- A company with little history still gets up to three names, with a note saying what they rest on.
- One reusable box on the "Needs an owner" tab and the Assign task form; the workflow notice only links there.
- The server records whether the manager took the first suggestion, the second, the third or someone else, so the weights can be judged later.
- Nothing is assigned automatically in this slice. The manager always chooses.

## Who may ask
The people who may hand a task out in that department: HR, the department's head, and a manager of that
department. The rule is copied exactly from task creation and reassigning (`TaskService`, `can_reassign`) and tested.
Anyone else gets **403**. The screens simply do not show the box to them.

## Who may be listed (hard rules, before any ranking)
An employee who is: active and not deleted; in **the task's department** (their role's department); has a **login**
(a linked user with an active membership). When a task already exists, its current owner is left out.
Nobody else is ever suggested, whatever their points.

## How the ranking works (changed 2026-12-03 after live testing; numbers in one file, `triage/weights.py`)
**First, groups. A higher group always comes first.** "Full" = load of 5 or more (overdue tasks count twice).
"Urgent" = due within 24 hours, or already past; no deadline is not urgent.

| Order | Not urgent | Urgent |
|---|---|---|
| 1 | staff with room | staff with room who are clocked in |
| 2 | head with room | head with room who is clocked in |
| 3 | | staff with room, not clocked in |
| 4 | | head with room, not clocked in |
| last | full people, lightest load first | the same |

**Then points order the people inside a group** (100 in all):

| Factor | Points | How it is worked out |
|---|---|---|
| Workload | 45 | each unit of load costs 9; a load of 5 or more = none |
| At work today | 10 | clocked in now (open attendance record) = full points, otherwise 0 |
| Experience | 20 | tasks they **completed in the last 90 days** (one scoring quarter) with the same KPI (else the same workflow step); 3 or more = full points |
| Punctuality | 15 | share of those finished by their deadline; **fewer than 3 = half points** and the reason says "too few to judge" |
| Fairness | 10 | days since a task was last given to them; 7 or more = full points; never given one = half points |

Ties: staff before the department head, then whoever has gone longest without a task.
If the task has neither a KPI nor a workflow step, experience and punctuality are zero for everyone and the reason
says "no KPI chosen". Numbers are never shown to the manager, only the reasons in words.

## Edge cases (each gets a test)
| Case | What happens |
|---|---|
| Nobody clocked in yet | still ranks; each shows "Not clocked in yet" |
| One eligible person | shown alone with "the only person in this department who can take it" |
| Nobody eligible | empty list and the reason: no active people with a login in this department |
| New company, no finished tasks | up to three names; note "Based on clock-in and workload only. No finished tasks to compare yet." |
| New joiner | experience 0, punctuality and fairness at half points, never last for that reason alone |
| A task with several people ("together" steps) | not a case here: the box is for one owner |
| Another company's people or tasks | never read (row security plus the company filter), tested |

## Server
- New module `backend/app/modules/triage/`, **read-only**, like scoring. It reads the other modules' tables through
  **its own repository**, so no finished module is edited. Only additive wiring: mounting the router in `main.py`
  and registering its one new model.
- `GET /triage/suggestions?department_id=&kpi_id=&workflow_step_id=&task_id=` returns, for each of at most three
  people: `employee_id`, `name`, `position_title`, `is_department_head`, `reasons` (list of sentences) and
  `clocked_in` (true/false) and `clocked_in_at` (a time the screen shows in the viewer's own timezone, so the
  sentences carry no clock time); plus `notes` (a list of sentences about the whole list, possibly empty, changed
  from a single `note` during the build because several can apply at once). Errors: 403 not allowed, 404 unknown department or
  task, 422 bad input. Suggestions are worked out when asked and never stored.
- `POST /triage/choices` body `{task_id, shown: [employee ids in order], chosen_employee_id}` is called by the screen
  after a successful assign; it saves one row (`triage_choices`: company, task, who was shown, who was chosen,
  rank of the chosen person or "other", when). A failure here never blocks the assign.
- **One migration**: the table `triage_choices` with row security like the other company tables.

## Screens
- New `components/SuggestedOwners.tsx`: asks the server, shows the reasons, clicking a name calls back with the
  person's id. If the call fails it says "Couldn't load suggestions" and the normal list still works.
- Used in `AssignInline.tsx` (Needs an owner) and `app/tasks/assign-task/page.tsx` (the main assignee; refreshes
  when the department, KPI or step changes). The extra-target rows of that form are **not** covered in this slice.
- `lib/triage.ts` for the calls and types; each new error message is written in `05_API_DESIGN.md`.

## Tests (backend)
Each hard rule alone; each factor alone; ordering and ties; every edge case above; the permission rule (HR, head,
manager of that department allowed; employee, manager of another department, executive refused); another company's
data never appears; the choice is recorded with the right rank. The scoring itself is a plain function with no
database, so most tests need no setup.

## Build order (one block at a time, each explained)
1. `weights.py` and the pure scoring function, with its tests.
2. The repository: the reads (people, attendance, task counts, finished tasks).
3. The service: filter, score, order, write the reasons.
4. Router and schemas, then the permission rule.
5. Migration, model, `POST /triage/choices`.
6. Frontend component, then the two screens.
7. Docs: `05`, `08`, `09`, `15` (a live-test stage), `10`, handoff.

## "Similar" means the same KPI or the same workflow step, not the same wording
Emmanuel asked (2026-12-02) whether embeddings would be used. **Not in this slice.** Same KPI and same workflow step
are exact, free, instant and easy to explain, and a workflow task always has a step. A standalone task with no KPI
and no step gets no experience points for anyone. Embeddings would cover that gap, but need a database extension
(pgvector) on the small server, a backfill of old tasks, and an outside AI call per task that sends customers' task
text to a provider (cost and privacy). They stay in slice 7 ("AI reads the task's wording"); decide then, after
slices 1 to 4 show how often tasks lack a KPI and step.

## What it cannot do
- It does not know about **leave** or **skills**: "available" means clocked in, experience means past tasks.
- Fairness counts when a task was *created* for someone; a reassignment is not counted.
- On a new company the suggestions are thin. They say so.

## To confirm before building
| Question | Recommendation |
|---|---|
| Experience window of 90 days, 3 tasks for full points (Emmanuel found 180 days too long, 2026-12-02) | Yes; tune later |
| Workload: overdue counted twice, 10 tasks = no points | Yes |
| A manager of the department may ask, not only the head and HR | Yes (same as creating tasks) |
| Record the choices in a new table (one migration) | Yes |
