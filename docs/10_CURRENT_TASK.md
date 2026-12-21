# Current Task

**Latest (2026-12-14): to-do 92 (merged, PR #102) and Stage 15 steps 1b, 5 and 5b passed live. To-do 91 part 2
is built on `confirm-delete-part-2`: merge, run Stage 16, then the rest of Stages 15 and 14. Nightly backups are skipped for now at
Emmanuel's request and are still to do (to-do 84; `14_PRODUCTION_TROUBLESHOOTING.md` section 15).**

**Earlier the same day: slice 1 (suggested owners) is merged (PR #98) and being live-tested:
`15_LIVE_TEST_PLAN.md` Stage 14. Steps 1 to 4 passed (step 4 after to-dos 88 and 89, merged as PR #99). Left:
steps 5 and 6. Local branch `slice-1-wrap-up`: to-do 90 (department add/edit/delete with Undo/Redo) built
there; merged (PR #100). Branch `confirm-delete`: to-do 91 part 1 (confirm-delete for departments and roles)
built; merge, run Stage 15, then build part 2 (workflow and objectives), then finish Stage 14.** Merging to `main` deploys by itself, migration included, so a backup before a
migration has to be taken **before pressing merge**. After that: the remaining live tests, nightly backups (needs the server password),
then slice 2 of `17_TRIAGE_AND_EARLY_WARNING_PLAN.md`. Design: `18_SUGGESTED_OWNERS_DESIGN.md`.
**Earlier (2026-12-01):** finish slice 0 of `17_TRIAGE_AND_EARLY_WARNING_PLAN.md` (merge and live-test to-do 85,
the remaining live tests, nightly backups when the server password is recovered), then **slice 1, suggested
owners** (plan confirmed). The text below is older.

**Live testing of the staging site, then fixing what it finds.** All twelve milestones that exist (M1 to M12) are
built; M13 (billing) is not. Emmanuel walks the product stage by stage with `15_LIVE_TEST_PLAN.md` and reports
what he sees; each finding is written into `09_PROGRESS.md` (a numbered to-do) and fixed in a small
branch, one commit per item. Working mode: propose first, build when he says so, one small block at a time with a
short explanation (see `CLAUDE.md`).

## Where we are (latest, 2026-11-14 night)

Emmanuel is live-testing Stage 7 (workflow) with the order in `15_LIVE_TEST_PLAN.md` ("Recommended order"). To-dos 36
to 39 (Start Workflow empty state, one person picker grouped by department, per-company working hours, turnaround
in days) are merged and deployed. He found that the financial year start month in Settings could not be changed;
**to-do 40 (branch `fiscal-year-setting`) makes it editable by HR administrators at any time and adds it to the
onboarding wizard** (no migration, no new deploy step beyond restarting the API). Once it is merged he finishes
Stage 7 step 1 (the template), then goes on: Stage 5, 6, 7 outcomes (and the new steps 8 to 11), 8, 10, Stage 11
steps 1 to 16, and Stage 9 last. We do each step together, one at a time.

**2026-11-15 update:** Emmanuel passed Stage 7 steps 12 to 16 and raised four more findings, built the same day as
to-dos 49 (department and position on the profile), 50 (people dropdowns show only the department's people, display
only), 51 (workflow templates visible only to the owning department, HR and executives; a manager builds only for
their own department) and 52 (a red count on "Tasks" that works without clocking in). Live tests: Stage 7 steps 17 to
20. Then the plan continues with Stage 5 step 2 (midnight auto-close), Stage 6, Stage 7 steps 4 to 9, Stage 8, 10, 11
and 9.

Also on `fiscal-year-setting` (same night): the step form window and drag-to-reorder (to-dos 41, 42), then, from his
Stage 7 finding that nobody was told about a new task, **a notification bell with an unread count (to-do 43) and
an email when a task lands on someone (to-do 44)**. Deploy for 44: restart celery_worker, and the server needs a
working mail setup (`RESEND_API_KEY`, `MAIL_FROM`, `APP_URL`, `EMAIL_STUB_MODE` off) to send real mail. Open
finding: after clocking in, Emmanuel expected to see tasks on the Tasks page and saw none; diagnosed as two design
gaps and built as **to-do 45 (a "Needs an owner" tab with inline Assign for department heads, and the step form
saying who receives a task) and to-do 46 (a step can count toward a KPI)**. Deploy also needs `alembic upgrade head`
(reaches `e6a3c8f14d27`). Emmanuel also raised the bigger question of the product being "too manual": the answer
(defaults over choices, nothing orphaned, one place to look, journey-based polish before new modules) is in
`08_DECISIONS.md` 2026-11-14 "Nothing is orphaned" and is the direction for the next work.

## Where we are (2026-11-14, end of day)

PR #69 (`company-restore`) is merged and deployed; Emmanuel live-tested the permanent purge on staging and it
worked. **Next: the rest of the live test** (see "Immediate next action" below), starting with Stage 11 steps 1 to
16 and the phone-width walkthrough. The notes below describe how we got here.

## Where we got to (2026-11-14, earlier)

- **Merged to `main` (PR #68):** the people flow, plan Undo/Redo, multi-company (create, switch), the replaced-head
  windows, the role-change 500 fix, and deleting a company (to-dos 22 to 32). Emmanuel live-tested Stage 2c and
  Stage 11 steps 17 to 28 and they passed.
- **Branch `company-restore` (this work, not merged yet):** to-do 33 (a bin icon on every company you own in
  "Your companies"), to-do 34 ("Deleted companies" with Restore) and to-do 35 (a daily job erases a company for
  good 30 days after it was deleted). Details: `09_PROGRESS.md` to-dos 33 to 35, `08_DECISIONS.md` 2026-11-14.
- After the merge, deploy needs `alembic upgrade head` (reaches `b7d31f9e2c60`) and a restart of the API,
  celery_worker AND celery_beat (a new daily Beat entry), then a hard refresh.

## Immediate next action

1. Run the full backend suite, push `company-restore`, Emmanuel merges and deploys.
2. Emmanuel live-tests Stage 11 steps 29 to 31 (name prefill, delete, restore).
3. He then continues the rest of `15_LIVE_TEST_PLAN.md`: Stage 11 steps 1 to 16 (messages, adding people, plan
   screens, menu and the phone-width walkthrough), and Stages 3 to 10 if not done. Stage 9 uses
   `backend/scripts/admin/stage9_time_helper.py` (`14_PRODUCTION_TROUBLESHOOTING.md` section 12).
4. Each new finding: explain the cause from the code, add it to the numbered to-do in `09_PROGRESS.md`, and build
   it when asked.

## Still open (not built)

- Purge extras (not built): erasing people's own login accounts, a "delete forever now" button, a record that a
  purge happened. (The purge itself is built: to-do 35.)
- Pending-invites list; "what changed" wording in the activity log; no in-app prompt for an existing account with
  an invite waiting; the plan history is shown only in onboarding and the backend does not gate on it; per-card
  Undo is not recorded in the history.
- Merging an already added department or role away (edits the Organization module, needs his approval); workload
  thresholds; a merged role does not re-check "max 3 critical roles per department"; no company-size field;
  payroll provider; a phone-width walkthrough of every screen; server security follow-ups; restoring CI
  (`git revert 53cf5b1`).
