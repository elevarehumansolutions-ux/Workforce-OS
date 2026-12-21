# Live test plan (staging), start to end

Purpose: walk the whole product on the live site the way a real company would, in order, and
write down what works and what does not. Work through ONE stage at a time. After each stage,
send the notes (what you did, what you saw, a screenshot if it looks wrong) before moving on.

The live API reports `"environment": "staging"`, so this is a safe place to test. Use a test
company, never a real customer's.

## Before you start

- Use a private/incognito window, so no old login interferes. For two people at once (an HR
  administrator and an employee) use two different browser profiles.
- Test company name: **Zenith Test Ltd**. Make every test email unique and real enough to
  receive mail, for example `yourname+hr1@gmail.com`, `yourname+chidi@gmail.com` (everything
  after the `+` still arrives in your own inbox).
- Keep a simple note per stage: **did / expected / saw**. A screenshot for anything odd.
- Time is UTC on the server and Lagos (UTC+1) on screen.

## Recommended order from here (2026-11-14; Stages 1 to 4 and Stage 11 steps 17 to 32 are done)

The stages are numbered by feature, but they feed each other, so walk them in this order. The numbers stay as
they are so other documents still point at the right place.

1. **Stage 7, steps 1 to 3 only (set-up):** a template with three steps in different departments, then two cases.
   Each department needs a head or a person who can receive the task (Stage 3 gave you people with logins).
2. **Stage 5, attendance:** the employee clocks in and out. Do this BEFORE touching tasks: an employee who has not
   clocked in is told to clock in first, so a task cannot be opened or completed without it.
3. **Stage 6, tasks:** assign, open without clocking in (expect the "clock in first" message), clock in, complete;
   a task with a deadline a few minutes away, let it pass; blocked and reassign. Do this for the workflow tasks
   from step 1 and for a department of your choice.
4. **Stage 7, steps 4 to 7 (outcomes):** overdue shows the money figure At risk, completing step 1 drops step 2's
   task on the right person, cancelling a case shows Lost, and the dashboard totals add up.
5. **Stage 8, notifications and audit log:** it collects the events from steps 3 and 4.
6. **Stage 10, settings and role limits** (quick, three roles).
7. **Stage 11, steps 1 to 14, then step 15 (the phone-width walkthrough).** Step 15 can also be done lightly while
   you do the stages above: whenever a screen looks wrong at a narrow width, note it.
8. **Stage 9, scoring, LAST:** it needs real tasks, KPIs and results inside the current quarter, which steps 1 to 4
   have just created for you.

**About time: only ONE stage depends on the calendar.** You never have to wait three months.

| What needs time | How to get it |
|---|---|
| Overdue tasks (Stages 6 and 7) | Minutes: give the task a deadline 2 to 3 minutes ahead; the overdue scan runs every 10 minutes. |
| Attendance auto-close past midnight (Stage 5, step 2) | Either clock in and check after midnight (Lagos time), or move the clock-in back a day as the database owner and run the job; see Stage 5, step 2. |
| Scoring and quarter close (Stage 9) | The helper `backend/scripts/admin/stage9_time_helper.py` runs the real nightly job "as if" it were another date, on the test company only. |
| The reminder two weeks before a quarter (Stage 9, step 5) | Not live: it depends on the real date. It is covered by a unit test. |

## Stage 1: Registration, email and login (M2)

1. Open the site, choose sign up, create the first account (this person becomes the owner).
   Expect: a message that a verification email was sent.
2. Open the email, click the link. Expect: the account is verified and you can log in.
3. Log in with the right password. Expect: you land in onboarding (Business DNA), not an error.
4. Log out, log in with a WRONG password. Expect: a clear "invalid email or password" message, no crash.
5. Refresh the page while logged in, then leave it 20 minutes and click around.
   Expect: still logged in (the session renews itself) or a clean return to login, never a blank error.
6. "Forgot password": request a reset, use the email link, set a new password, log in with it.
7. Try signing up again with the same email. Expect: a clear "already registered" message.

## Stage 2: Business DNA and the business plan (M5 + blueprint)

1. Fill Business DNA: company name, industry, what you sell, mission, capital investment (for
   example 25000000), timezone. Save. Expect: you move to **Your business plan**.
2. Wait up to about two minutes. Expect: a "preparing" message, then the plan appears.
3. Check the plan: objectives with key results; departments with a share of the capital that
   adds up to 100%; the by-department chart showing revenue target and estimated profit; clicking a
   department opens its roles and numbers; critical roles marked; KPIs with weight, target and
   plain-words direction; the word "AI" appears nowhere.
4. Skip one department. Expect: its share passes to the others and the total stays 100%.
5. Edit a name, then Add it. Add one position and check its department and boss come with it.
6. Press Accept all. Expect: everything is created, nothing is lost, errors (if any) are listed.
7. Continue to Invite Team. Expect: no old Organization / OKR / KPI steps in the way.

### Stage 2c: Change history, Undo and Redo (onboarding plan review)

Do this on the plan screen (OS Structure), right after Stage 2, before pressing the last Accept all.

1. After your first change a box appears under the "Accept all" bar: "Last change: ..." with **Undo last
   change** and, after an undo, **Redo**. "All changes (N)" opens the list (newest first, 20 at most).
2. Add a department. Expect "Added department "X"". Undo last change: the department is gone from the real
   structure (check Organization Structure in another tab) and waits again on the plan. Redo: it is back.
3. Merge a suggested department or role into another one. Undo last change: both are separate again, with the
   capital shares they had before. Redo: merged again. Do this in the org chart section too.
4. Edit a role's wording and add it. Undo: it waits again with the ORIGINAL wording. Redo: your wording is back.
5. Skip a department that has roles under it. Undo: the department and everything skipped with it wait again.
6. Add a department, then add one of its roles (two changes). In "All changes", try Undo on the older one:
   expect it is not offered and the reason says to undo the role first. Undo the newer, then the older: both work.
7. Undo two changes, then make a new change. Expect the Redo button and the "undone" lines are gone.
8. Use the Undo button on a card (not the Changes box) for something you added. Expect its line in "All
   changes" reads "undone from its card" and has no Undo.
9. Give someone the role in Add Employee (another tab), then try to undo the change that added the role.
   Expect a refusal in words and nothing changed.

### Stage 2b: Invite Team (the last onboarding step)

Invite Team is about LOGINS, not about the positions accepted in the plan. An invite is an email
plus a system role; the person's department, position and manager are set later, when they are
added as an employee (Stage 3). So you do NOT need one person per accepted role.
1. Send four invites, using plus-addresses that all arrive in your own inbox: `+hr2` as HR
   Administrator, `+manager` as Manager, `+chidi` as Employee, `+exec` as Business Executive.
   Expect: "4 invites sent", each marked "Invite Pending".
2. Try an invite with the email or the role left empty. Expect: a clear message, nothing sent.
3. Invite the same email twice, and invite an email that is already registered. Expect: no crash. An email
   that already has an account (changed 2026-11-13) is NOT added at once: it shows "Invite pending: already has
   an account" and they join by accepting (see Stage 11, step 19). Inviting someone who is already a member of
   your company gives a clear "already a member" message.
4. Press Finish. Expect: you land inside the app (dashboard), and onboarding does not come back.
5. In a second browser profile open one invite email, accept, set a password, log in. Expect: that
   person lands in the app and sees only what their role allows (compare HR, manager, employee).

## Stage 3: People, roles and the org-chart picker (M4)

1. Add an employee with "Choose on chart" for position and manager. Expect: the chart opens, the
   new person shows as a dashed box, clicking sets the field.
2. Add three more people across two departments, each with a different manager.
3. Invite one of them to log in (role employee). Open the invite email in the second profile,
   accept, log in as that person. Expect: an employee sees only employee screens (no HR settings).
4. Try to delete a position that has a person in it. Expect: a clear reason, not a crash.

## Stage 4: Strategy and KPIs screens (M6, M8)

1. Open Strategy. Expect: the plan's objectives grouped by department; under each key result the
   KPIs that measure it.
2. Open KPIs for a department. Expect: weight, target, what is good, expected contribution; the
   department's revenue target and profit at the top. Weights add up to 100.
3. Try to make weights add up to more than 100. Expect: refused with a clear message.

## Stage 5: Attendance (M9)

1. As the employee: clock in, then clock out. Expect: times recorded, shown in Lagos time.
3. (to-do 47, do after step 1 on a new working day, or after step 2 clears today's record) The sign-in prompt: sign out,
   sign in as an employee who has NOT clocked in today, during working hours on a working day. Expect a window
   "Clock in to start your day" on the first page. "Clock in" shows "You're clocked in"; "Not now" closes it and it
   does not return on the next page. Sign in as HR with no employee record: no prompt. Outside working hours
   (before the start or after the end): no prompt. After clocking out, moving around does not bring it back.
2. Clock in and leave it past midnight (Lagos time): expect an automatic close (the job runs at five past every hour).
   To test without waiting for midnight, as the database owner move that clock-in back a day, then run the job now
   (see `14_PRODUCTION_TROUBLESHOOTING.md` section 14; TEST company only):
   expect the record to be closed and the employee told.

## Stage 6: Tasks (M10)

1. As HR/manager: assign a task with a deadline, linked to a KPI, to the employee.
2. As the employee WITHOUT clocking in: open the task. Expect: told to clock in first.
3. Clock in, open it, complete it. Expect: status and time recorded.
4. Create a task with a deadline a few minutes away and let it pass. Expect: it shows overdue and
   the assignee and head get a notification (the scan runs about every 10 minutes).
5. Mark a task blocked with a reason. Expect: the reviewer is notified; approve it; the task is no
   longer overdue.
6. Reassign a task. Expect: the new person is told.
10. (to-do 59) Deciding from the task page, and two waiting blocks. As the employee mark a task blocked, press Unblock,
    then mark it blocked again (two blocks wait). As the reviewer open Tasks: the page opens on "All tasks I can see"
    (the employee's own page still opens on "My tasks"). Open the blocked task: the Block history shows a panel "A block
    on this task is waiting for your decision" with Approve… and Reject, and says the decision covers both blocks.
    Approve with 1 hour: BOTH blocks show Approved, the task's deadline moves by 1 hour once (not 2), and the employee
    gets ONE notification. On Blocks to review the same task shows as ONE card with both blocks listed and one set of
    buttons. The employee's "Mark blocked" form warns if a block is already waiting.
9. (to-do 58) A block left waiting. As the employee mark a task blocked and leave it unreviewed. As the database
   owner move its `blocked_at` back about 25 hours (the same idea as `14_PRODUCTION_TROUBLESHOOTING.md` section 14,
   on `task_blocks`), then run the scan (`celery -A app.core.celery_app call app.modules.tasks.tasks.overdue_scan`).
   The reviewer (the employee's reporting manager, else the head, else HR) gets "Block waiting for your review"; it
   opens Blocks to review. Move it back to about 49 hours and run the scan again: HR gets "A block has waited 2 days
   1 hour for review" (and the reviewer is not told again). Decide the block: nothing further.
8. (to-do 57) The reviewer sets the time. As the employee, open a task and press Mark blocked: there is an optional
   "How much extra time do you think you will need?" (say 2 hours) and a note that the reviewer decides. As the
   reviewer open Blocks to review: the block shows "The person asked for 2 hours more". Press Approve…: a panel asks
   "How much extra time does this task get?" with quick choices and a custom amount, pre-filled with 2 hours, and
   shows the new deadline. Choose 1 day and confirm: the task is NOT "Blocked" any more (no need to press Unblock),
   its page says "Deadline = the written deadline (...) + 1 day of extra time given by reviewers", and the Block
   history shows the block's length, who approved it, when, and "Extra time given: 1 day". The employee's bell says
   who approved, how much, the new deadline and that the task is open again. Pressing Unblock afterwards is not
   offered. Reject a second block: the task goes back to its own deadline and is not "Blocked".
7. (to-do 56) The reminder before a deadline. Give the employee a task with a deadline about 3 hours ahead (it lives
   3 hours, so the reminder is due in its final hour: about 2 hours from now) and wait. The scan runs every 10
   minutes; in the final hour the employee gets "Due soon: <task>" in the bell and by email, saying when it is due
   and asking whether something is holding it up; clicking it opens the task with the block form ready. The head
   gets nothing yet. After the deadline the employee gets "Task overdue" but NOT a second "Was something holding it
   up?". A task due in 30 minutes gets no reminder (too short) and still gets the old question after the deadline.

## Stage 7: Workflow and the money figure (M11 + task cost)

1. Build a template with three steps in different departments. (To-do 39: the step form has a "Turnaround" number
   with an Hours/Days choice and a line saying how long one day is for your company. Give step 1 "1 day", step 2
   "6 hours" and leave step 3 empty: the list shows "1 business day", "6 business hours" and "No deadline". Edit
   step 2 and switch it to "1 day": only the days shows afterwards.)
   (To-dos 41 and 42: "+ Add step" opens a wide window and adds at the end. Between two steps click "+ Add a step
   here": the window title says "Add a step before step 2 (...)" and the new step lands there. Drag a step by the
   ⠿ handle to a new place: the numbers change at once and stay after a refresh. Up and Down still work. With a
   case running on the template, a drag is refused with a message and the step goes back.)
2. Start a case with a client figure (for example 2000000) and NO deadline. Expect: the warning
   before saving; save without a deadline.
3. Start a second case with a figure and a deadline.
4. Let step 1's task go overdue. Expect: the case shows the figure **At risk**, the tracker's Value
   column and the dashboard card agree, and the figure is counted once.
5. Complete step 1. Expect: step 2's task appears for the right person.
6. Cancel the second case with a reason. Expect: the figure shows **Lost**, the open task closes.
7. Check the dashboard totals add up (at risk, lost, secured, on track).
8. (to-do 38) Working hours. Settings > General > "Working hours": it shows 9 AM to 5 PM, Mon to Fri unless changed.
   As an HR administrator change it to 8 AM to 5 PM and press "Save working hours": "Saved." and "Now: Mon to Fri,
   8 AM to 5 PM". As a manager or an employee the same card is read-only ("Only an HR administrator can change
   this"). Try to make the day end before it starts: refused in words. Start a case with a step of 1 hour just
   before closing time: the deadline falls the next working morning, counted from 8 AM, not 9 AM. A task created
   BEFORE the change keeps its old deadline.
9. (to-do 38) On a NEW company's first onboarding page (Business DNA) there is a "Working hours" block under the
   timezone; change it, press Continue, and check it in Settings afterwards.
10. (to-do 40) Financial year. Settings > General > "Financial year" now has a month dropdown (it used to be
    greyed out). As an HR administrator pick April and press "Save financial year": "Saved." and "Now: April";
    reload the page and it still says April. Put it back to January. As a manager or an employee the card is
    read-only ("Only an HR administrator can change this").
11. (to-do 40) On a NEW company's onboarding Business DNA page there is a "Financial year starts in" dropdown
    under the working hours; pick a month, press Continue, and check it in Settings afterwards.

12. (to-dos 43 and 44) Being told. Start a case whose first step has a default person (or a department head) who
    can sign in. In another browser window, signed in as that person, a red number appears on the bell in the top
    bar within a minute (sooner on a page change); click it: the Notifications page lists "New task: ..." or "A
    task for ... needs an owner"; opening one drops the number. The same person is also sent an email with an
    "Open the task" button (needs a real mailbox, a real `RESEND_API_KEY` and `EMAIL_STUB_MODE` off; in stub mode
    read it in the celery_worker log: `docker compose logs celery_worker | grep "STUB TASK EMAIL"`). Check
    that a task you give to yourself does NOT email you.

17. (to-do 49) Open "My profile" as an employee, as a department head, and as HR with no employee record. Expect:
    Department and Position (and "Head of <department>" for the head); "No department yet" for HR with no record.
18. (to-do 50) Edit a step: before choosing "Done by", "Default person" says "Choose the department first". Choose
    Dispatch: only Dispatch's people are listed. Change to Sales: the person and the KPI are cleared. Same for a
    "Done together" department's person, on Assign task (and its extra departments), the inline "Assign to" on Needs
    an owner, and Reassign on a task. A step saved earlier with someone from another department still shows that
    person, marked "(not in this department)".
19. (to-do 51) Templates belong to their department. As an employee of Dispatch: the template list shows Dispatch's
    templates only. As the Sales manager: Dispatch's template is not listed, and opening its address says it was not
    found or belongs to another department; Start Workflow does not offer it. As HR and as an executive: every
    template is listed. As a manager: New template offers only your own department. A Sales person who takes part in
    a Dispatch step still gets their task and can open the case, but cannot open the template.
20. (to-do 52, changed the same day) There is NO red number on "Tasks" any more (the bell is the one signal). Give a
    not-clocked-in employee a task: the bell shows 1; the Tasks page says "Clock in to see your tasks".
21. (to-do 53) Open a task from the TASK LIST (not from the bell): the bell's number drops by one at once. Open another
    from the bell: same. A notification about a different task stays unread.
24. (to-do 64) The deadline hint. On Assign task, a task's Edit, Reassign, and the inline Assign on "Needs an owner",
    every deadline box has a line under it saying how far away the chosen time is: pick a time 3 minutes ahead and it
    says "That is in 3 minutes (...)"; leave the date on tomorrow and it says "That is in 1 day"; pick a past time and it
    says in amber "That time has already passed". On a task that has extra time from a reviewer, Edit also warns that the
    box sets the WRITTEN deadline and the real one is that plus the extra time.
23. (to-do 55) Choosing the KPI. On Assign task choose a department that has exactly ONE KPI: it is already chosen, with
    a note and its description and target underneath; choose a department with several KPIs: nothing is chosen, the
    empty choice says "Not linked: it won't count in performance scores", and picking one shows its description and
    target. Same in the workflow step form (and each "together" department). On a task's edit form the list shows the
    KPIs of the task's department.
22. (to-do 54) On a long page (the employee directory, a long template, the audit log) scroll down: the left menu stays
    in view with the person's name and Sign out at the bottom, and the page scrolls on its own. Check it on Settings,
    Team Management and an employee's page too (they draw their own menu).
14. (to-do 48) A step several departments do together, rule "everyone". Edit a step: under "Done together with other
    departments" press "+ Add a department", choose another department (and optionally a person), keep "When every
    department has finished its part", save. The step list says "Together with <department>...". Start a case: the case
    page shows the step with ONE LINE PER DEPARTMENT (each with its own "Open task"), and BOTH people (or heads) get a
    bell notification and an email. Complete one department's task: the case stays on that step. Complete the other:
    the next step's task appears.
15. (to-do 48) Rule "the lead decides". Change the step to "When the department chosen under Done by finishes". Start a
    case. Complete the helper department's task first: the case does NOT move. Start another case and complete the lead's
    task first: the case moves on, the helper's still-open task is closed with "The lead department finished this
    step", and that person is told. On a task of a together step the task page explains it and links to the case.
16. (to-do 48) One task for several departments. Tasks > Assign task: choose a department, then under "Also needs other
    departments" add one or two more (naming a person where you may). Create it: each department's person or head is told
    and emailed; open one task: "The same task is also assigned to" lists the others you may see. Completing one does not
    complete the others.
13. (to-dos 45 and 46) Nothing is orphaned. (a) Edit a step: "Counts toward KPI (optional)" lists only the
    step's department's KPIs; pick one and save; the step list shows "KPI: <name>"; start a case and open its
    task: Linked KPI shows that name (a task from a step with no KPI says "Not linked to a KPI, so it does not
    count toward performance scores"). (b) On a step with NO default person, the form says who receives the task
    ("goes to <head>, the head of <department>", or HR if there is no head). Start a case; sign in as that
    department's HEAD: the Tasks page opens on "Needs an owner (1)", with the task and an "Assign to" picker;
    choose someone and press Assign: the row disappears, the count drops, and the person gets a bell
    notification (and an email). A manager who is NOT the head sees no picker.

## Stage 8: Notifications and the audit log (M3)

1. Open Notifications. Expect: the events from stages 6 and 7, with working links.
2. Open the audit log as HR. Expect: who did what and when, for the actions above.

## Stage 9: Scoring and dashboards (M12): needs the time helper

Scoring works in quarters, so this stage uses the helper `backend/scripts/admin/stage9_time_helper.py`
(commands, with line-by-line explanations, in `14_PRODUCTION_TROUBLESHOOTING.md` section 12). It runs
the REAL nightly job as if it were another date, on the TEST company only. No fiscal month is changed.
0. **The graphs (to-do 65), check them on the current quarter before using the helper.** Company
   performance: two charts "last four quarters" (company score, punctuality), each segment green when it rose, red when it fell, with an arrow and the points change above (a
   quarter with no data is a gap in the line, never a drop to 0) and two bar charts, goals and punctuality
   per department, with a thin line at 100. Department: a coloured bar of on time (green) / late (amber) /
   not done (red) with the numbers under it, and a bar per person. Person card: a bar per KPI. Leaderboard:
   a bar per person. Dashboard "Value of your jobs": one bar split secured / on track / at risk / lost.
   Every chart has a "View as table" button that shows the same numbers; a person with no score shows
   "No data yet" and no bar. Check it at phone width too.
0b. **A department head's view (to-do 66).** Log in as a head who delegates their work (for example
   Adaeze, head of Dispatch). On Performance > My performance, expect a blue box "You head Dispatch" with
   the department's two numbers and the button "Open Dispatch performance", ABOVE their own (maybe empty)
   card; the button opens the Department screen on their department, with the trend, task split and a bar
   per person. Log in as a plain employee: no box. A manager who is not a head: no box, but the
   Department view button still works for their own department.
1. Before running it, have real data in the current quarter (Q4 2026, Oct to Dec): tasks done on time,
   late and not done, linked to KPIs; manual KPI results; and one department whose KPI weights add up to
   LESS than 100 (for example one KPI at 70%).
2. Run `show`, then `run --on 2027-01-02`. Expect `closed_previous_period: True`.
3. Open Performance for the quarter 2026-10-01 to 2026-12-31: a person's performance card, the
   department summary with its two numbers (the short department says "Scored on 70% of its KPI
   weights" and its score is not lowered), the leaderboard (HR, executives and managers only), and "no
   data yet" wherever there is no data, never zeros.
4. As an HR administrator open Notifications: ONE "A department's KPI weights are not at 100%" for the
   short department; its link opens the KPIs screen on that department. Run `run --on 2027-01-03` again:
   no second reminder.
5. Two weeks before a quarter the KPIs screen shows an amber note for a short department (the real date
   must be within 14 days of 1 Jan/Apr/Jul/Oct, so this is checked by reading the code and the unit test,
   not live, unless you test in mid-December).
6. `unfreeze --quarter-start 2026-10-01`, add one more task, `run` again: the figures change.
12. **Fixes from the data setup (to-dos 67 to 71).** (a) Assign task: the deadline is a calendar for
   the date plus hour, minute and AM/PM drop-downs (no typing); pick a time that has passed and save: it
   is refused with the message under the deadline box; the quick buttons (In 1 hour, Tomorrow 9:00 am and
   so on) fill the whole picker and the hint shows the distance. (PASSED 2026-11-18 for the buttons and
   the refusal; the drop-down picker is the revision to check.)
   On an overdue task, edit only the title and save: it works; change its deadline to a past time: refused.
   (b) Press "Create and add another": "Created: ..." appears, department, goal and deadline stay, title
   and person are cleared. (c) KPIs screen as HR: the result box says "type a number only (in %), the
   target is ...". Type a result and save, then open the department screen (as the head) WITHOUT running
   anything: the goals number has changed at once.
11. **The written summary (to-dos 72 and 73).** On Company performance for Oct to Dec 2026 the summary
   box shows "written {date}" and, if the text is not final, an amber note saying it can be older than the
   figures. Then run the helper's new command `summary --on 2027-01-04` (section 12 step 3b of the
   troubleshooting doc) and refresh: the box says "Final for this quarter", the amber note is gone, and
   the numbers in the text (company punctuality 65.8, 12 on time, 1 late, 6 not done, unless data changed
   since) match the page. It must not name a person. (In real life no one runs this: the night a quarter
   closes the scoring job now queues the summary by itself, decision 2026-11-17. The helper's `run` does
   NOT queue it, because the queued job would use the real date, so for the test company use `summary`.)

## Stage 10: Settings, roles and limits (M2, M13 not built)

1. As each role (HR, manager, employee) open Settings and the menu. Expect: HR-only screens hidden
   or refused for others, never half shown.
2. Billing and usage: HR only; the usage list shows the plan-generation calls.

## Stage 11: Re-test of the problems found during testing (do this AFTER Stage 10)

Each one is a problem found in a live test and fixed on 2026-11-11 (numbers refer to the to-do in
`09_PROGRESS.md`). Do them last so they do not change the flow of the stages above. Deploy the branch
first (`alembic upgrade head`, restart the API and Celery, hard refresh the browser). For each: do
what is described, and send what you saw.

**A. Messages and labels**
1. (9) Add an employee with the work email left empty or typed without an "@". Expect "Work email: Enter
   a valid email address, for example name@company.com", NOT "Validation failed". Try the same in Invite
   Team with `ssssss`.
2. (4) Add your own objective, then "+ Add a key result". Expect the date field to be labelled "Achieve
   this by (optional)".
3. (11) As a SECOND HR account, and as a business executive, open the dashboard "Recent activity" and
   Settings > Audit Log. Expect sentences with real names ("Ada sent a team invite"), not "Someone
   invite invite".

**B. Adding people**
4. (12, 13) Add an employee. Expect "Save and add another" to stay on the form with a green "Added X" and
   keep the role and start date, and "Save and finish" to go to the directory (not the profile page).
5. (12) In the manager dropdown expect "Name, Position (Department)". With the boss role empty expect a
   note "Nobody holds ... yet", and in "Choose on chart" empty roles marked "Vacant".
6. (12 step 2) Add the boss LAST: add a Sales Rep first, then their Head of Sales. Expect the rep to
   report to the head without you choosing it, and the green notice to say so. Give someone a manager by
   hand, then add their boss: that person must NOT change.
7. (14) Add two people to one role. Expect a warning "the role will then be shared", the chart tag "shared
   by 2", and no automatic manager link through that role.
8. (15) Organization Structure: the roles chart at the bottom lists who holds each role (or "Vacant"); each
   department with no head and one person in its top role shows "Suggested: X ... Make them head"; the Head
   dropdown shows "Name, Position".

**C. The business plan (onboarding wizard, or "Prepare a new set")**
9. (1) Add a department, then press **Undo** beside "Added". Expect a window counting what goes with it;
   after Undo everything is waiting again and can be added a second time.
10. (1) Add a role by hand under an added department, then Undo that department. Expect a refusal naming
    the reason, and nothing changed.
11. (2) Merge one suggested department into another. Expect "You merged X into this. Undo merge" on the
    target. Press it: the plan is exactly as before. Merge again, add the target: Undo merge is refused.
12. (3) Skip a department. Expect its roles, objectives, key results and KPIs to show "Skipped" at once.
13. (5, 6, earlier) KPI step: make the weights of one department add up to less than 100, then delete the
    last KPI. Expect it to be allowed, with "X% unused".

**D. Menu, profile and phone**
14. (10) Click your name at the bottom of the menu. Expect "My profile" and "Sign out". Open My profile:
    your details, change password, sign out.
15. (10) Make the browser window narrow (or use a phone). Expect a top bar with a ☰ button that opens the
    menu. Walk every screen at that width and write down each one that breaks (tables, org chart, wizard,
    KPI forms): each becomes its own to-do. **DROPPED 2026-12-02 (Emmanuel): the product is a desktop
    application, so a phone layout is not tested or built.** The top bar with ☰ stays as it is.

**D2. The people flow (added 2026-11-13; use plus-address emails you can read)**
17. (16) Open the dashboard's Recent activity and Settings > Audit Log after adding an employee and sending an
    invite. Expect "added employee Chidi Okafor (chidi@x.com)" and "invited chidi@x.com", never just "added an
    employee".
18. (17) Invite a teammate WITH a name ("Ngozi Eze"). Open the invite email: the page says "Join <company>" and
    shows the name already filled in; you only choose a password. Invite another WITHOUT a name: the page asks for it.
    From Add Employee, tick "give login access": the accept page shows the employee's name too.
19. (21) Make a mistaken account: sign up a plus-address as a new company, verify it. As HR of your test
    company, invite THAT email. Expect: "Invite pending: already has an account, they confirm with their
    password"; the person is NOT in Team Management yet. Open the invite email: the page asks only for the
    existing password. After joining, their name menu shows "Switch company (2)" and the company name; the
    switch screen opens either company. In the new company they have the role you gave, in their own one they
    are still HR.
20. (21) Invite the same email again: "already a member". Deactivate them in Team Management: their switch into
    that company is refused.
21. (19) Invite a teammate from Invite Team (no employee record). Open Employees: the amber box says "1 person has a
    login but no employee record" with "Create employee record"; the button opens Add Employee with the name and
    email filled in and the login already linked. Team Management shows "No, create one" before and "Yes" after.
22. (18) On Add Employee choose a department's top role, tick "Make this person head of <department>". Expect, if
    the department already has a head, "currently headed by X. Ticking this replaces them", and the login role
    set to Manager. Save, open Organization Structure: the head is shown.
23. (5, 18) Open Employees > Org chart. Expect every role with its people, "Vacant", "shared by 2", a star on
    each head. Click a person: open profile, make head of their department, change their access level; the
    chart updates.
24. (24) With a second browser profile, sign up as a founder and stay on the Business DNA step. From another
    company, invite that email. Open the invite link in the founder's browser and enter the password. Expect
    "You've joined X. Nothing changed in the company you were working in". Go back to the Business DNA page and
    save it: it must save without "insufficient permission". Name menu > Switch company (2) opens the other one,
    and switching back works.
25. (22) Employees page, signed in as the founder who has no employee record: your own row says "This is you" and
    the button reads "Create your employee record"; it opens Add Employee with your details filled in.
26. (23) In the org chart, make someone else head of a department that already has a head who has a login. Expect
    the green message plus "X is no longer head of Sales. Their access level is still Manager. Change it"; the
    button opens X so you can change the level. On Add Employee with "Save and add another" the saved message
    says the same. UPDATED (to-do 30): the note is now a WINDOW that opens at once, "X is no longer head of Sales.
    Their access level is still Manager", with a dropdown, **Save** and **Keep Manager**. Check it in all three places:
    the org chart (after "Make head", the person's window closes first), the Head dropdown on Organization
    Structure, and Add Employee with "Make this person head" ticked (with "Save and finish" the directory opens only
    after you close the window). Pick a new level and Save: the person's level changes (check Team Management). Press
    Esc or click outside: nothing changes. Replace a head who has NO login: no window.
    Also in step 23: clicking a person on the org chart opens their details in a window (X, Esc, or a click outside closes it).
27. (25) Onboarding, first page: the Business DNA box lists vision, mission, core values, business model, revenue
    drivers, operational drivers, customer value drivers and performance philosophy, in the label and in the
    placeholder.

28. (28) With ONE company, open the name menu: "Companies" is there. Open it: "Start another company", "You own 1
    of 3". Type a name and "Create and open it": you land on that company's Business DNA, empty. Open the menu
    again: "Switch company (2)"; switching back shows the first company with its own people. Create the same
    name again (any capitals): refused in words. Create a third company, then try a fourth: the button is
    disabled at 3 and says why. Double click "Create and open it" once on a fresh name: only one company appears.

29. (31) Create another company ("Start another company"). Expect the first onboarding page to open with the
    company name ALREADY filled in (you can still change it).
30. (32, 33) Delete a company. Open "Your companies": a small bin icon sits beside every company you OWN (none on
    companies you only joined). Press the one of a company you are NOT currently in: a window asks for the name
    and your password; the red button stays disabled until the name matches (capitals do not matter). Try a wrong
    password: "That password is not correct." and nothing is deleted. Then delete: you stay where you are, the
    company leaves the list and a green line says it can be restored. Now press the bin of the company you ARE in
    and delete it: you land on the dashboard of your other company. With ONE company only: the bin is greyed out
    and says why. A teammate who was in the deleted company cannot enter it any more (they are sent to log in); a
    pending invite to it no longer works. After deleting one of three companies, "Start another company" works again.
31. (34) Restore. Under "Your companies" a "Deleted companies" box lists what you deleted, with the date and a
    **Restore** button (only the owner who deleted it sees it). Restore: the company is back in the list and a
    teammate who lost access with the deletion can enter again; someone an HR administrator had removed BEFORE the
    deletion stays removed. Try restoring while you own 3 companies: refused in words. Delete a company, create
    another with the same name, then restore the first: refused in words ("already have a company with that name").

32. (35) Permanent purge (TEST companies only, this is irreversible). On the live site: make a throwaway company
    ("Purge Test Ltd") with a department, a role and two people, then delete it from "Your companies". Check the
    delete window warns about 30 days, and the Deleted companies box shows "Erased for good on <date 30 days away>".
    To avoid waiting a month, pretend it was deleted long ago, as the database owner (get the id from query 1 in
    `14_PRODUCTION_TROUBLESHOOTING.md` section 13; ONLY this one throwaway company):
    `UPDATE organizations SET archived_at = now() - interval '31 days' WHERE id = '<id>' AND name = 'Purge Test Ltd';`
    Then run the scan now (command 3 of the same section, "After 30 days") and read the log (command 2): expect one
    "Deleted company erased" line. Then: the company is gone from the Deleted companies box, and your other company
    still has all its own people and plan. In the database, `SELECT count(*) FROM employees WHERE organization_id =
    '<id>'` (as owner) is 0.

**E. Scoring (needs the helper in Stage 9)**
16. (7, 8) Done inside Stage 9: the reminder for a department below 100% and "Scored on X% of its KPI
    weights".

## Stage 12: Billing without usage, and moving people and roles (to-dos 78 and 80)

Deploy first (rebuild the api and frontend; no migration; hard refresh).

1. As HR open Settings. The menu says "Billing", and the screen shows billing history only (no usage, no cost box).
2. Open a person's profile who heads a department and press **Move**. Choose another department and role. Expect a
   "What will change" box (loses headship, new manager, unfinished tasks listed). Cancel: nothing changed.
3. Move them. The profile shows the new role and department; the old department has no head.
4. Move someone using **+ Create a new role here**. The role exists once and holds them.
5. Employees > Org chart: drag a person's name onto a role in another department; the same window opens with that
   role chosen. Drag a role box onto a department name at the top; confirm. The role and its people move.
6. Press "Move role" and "Move to another role" (the phone way). As a manager: no drag, no move buttons.
7. (to-do 82) Settings > Audit Log. Old and new entries: a move reads "moved employee X to Role (Department)"; a
   reassignment reads "reassigned task T from A to B"; "Show what changed" lists lines such as "Role: A → B" with
   no long ids; deadlines show in your local time. The dashboard's Recent activity uses the same sentences.

8. (to-do 85; rebuild the frontend first) As HR press "Move role" and choose a department: a "Reports to" list
   appears with that department head's role chosen. Move it. A green message with **Undo** shows above the chart,
   and the moved box sits under the new boss with a green outline. Press Undo: department, place and any
   headship are as before.

## Stage 13: Attempt limits and backups (to-do 84)

Deploy first (rebuild api and frontend; no migration).

1. With an email nobody uses (so no real account is blocked), enter a wrong password 11 times. The 11th says
   "Too many attempts. Wait 15 minutes and try again." (or fewer minutes). Your own account still signs in.
2. Sign in normally and use the app: nothing else changed.
3. On the server: take a backup and run the restore check (`14_PRODUCTION_TROUBLESHOOTING.md` section 15); add the
   cron line; next morning check the log; copy one backup to your laptop.

## Stage 14: Suggested owners (to-dos 86 and 87)

**Merging to `main` deploys by itself** (`.github/workflows/ci-cd.yml`: pull, rebuild, `alembic upgrade head`).
Before testing, check on GitHub > Actions that the run for the merge is green (it reaches `a6d2f81c5b39`). Use a company with a department that has at least three people with active accounts, one of them
clocked in, and one KPI. Sign in as that department's head or HR.

1. Tasks > "Needs an owner" > press Assign on a task of that department. A "Suggested owners" box appears above the
   person list with up to three cards. Each card shows the name, position, "Department head" if it is the head,
   "Clocked in since 09:12" (your local time) or "Not clocked in", and short reasons such as "2 open tasks" or
   "Finished 3 similar tasks recently".
2. Click the second card. Nothing is assigned yet; the "Assign to" list now shows that person and the card is
   highlighted. Press Assign: the task moves to that person and they are notified.
3. Assign task form: choose a department. The box appears under the goal and deadline fields. Choose a KPI: the
   cards may change order. Click a card, create the task. It opens assigned to that person.
4. (to-dos 88, 89) With only the head clocked in and no deadline: staff with room are listed before the head. Set
   a deadline two hours ahead: the head moves to first and a note says people who are clocked in come first. Use
   "Create and add another" on one person: their open-task number rises each time without reloading, and at a load
   of 5 (overdue counted twice) their card says "already a full load" and they drop behind everyone with room.
5. A department with nobody who has an account shows "No one in this department can be suggested yet" and the
   normal list still works.
6. As an employee or the manager of another department the box is not offered or says it could not load;
   assigning by hand still works either way.
7. (Server) After step 2 one row exists in `triage_choices` with `rank_of_chosen` 2.
   Not built yet: suggestions for the extra departments of a shared task, and leave or skill information.

## Stage 15: Departments, with Undo and Redo (to-do 90; also unblocks Stage 14 step 5)

Merging deploys (no migration). Sign in as HR, open Organization Structure.

1. "+ Add department", name "Test Desk". It appears. Add "test desk" again: "already exists" in the window.
1b. (to-do 92) With no role in Test Desk: the Reporting chart below lists it as "No roles yet"; "Add its first
   role" selects it in the form. On Employees, Org chart, it is a dashed box under "Company". After adding a role
   the dashed box and line are replaced by the role. (Do step 2 before adding a role, or use a second department.)
2. Assign task form, choose Test Desk: the suggestions box says nobody can be suggested yet (Stage 14 step 5).
3. Edit it (rename, tick critical, revenue 10). Undo: old values. Redo: new values.
4. Delete it. Undo: it is back with the same values. Redo: gone again.
5. (to-do 91) Delete a test department that has a person in a role, a KPI and an open task: the window lists each
   by name. Choose a department to take over, keep "Move these tasks", Confirm delete. The person and the task are
   now in that department, the person is notified, the KPI is gone. Repeat with "Cancel them": the task is
   cancelled with "Department deleted: ...". Undo brings back only the department.
5b. Roles editor, Delete a role someone holds: choose the role they move to, Confirm. Roles that reported to the
   deleted one now report to its boss.
6. Change a head, then Undo: the previous head is back.
7. Reload the page: Undo and Redo are gone.
8. A manager sees no Add, Edit, Delete, Undo or Redo.

## Stage 16: Confirm-delete for workflows, goals and the plan (to-do 91, part 2)

Sign in as HR.

1. Workflow templates: make "Delete test" with two steps and start a case on it. Open the template and Delete step 1:
   the window lists the open task. Confirm. The task is cancelled and the case now waits on the next step.
2. Delete the template: the window lists the running case and its task. Confirm. The case shows as cancelled with
   "Workflow deleted: Delete test".
3. Strategy: add an objective with a key result and a KPI measuring it. Delete the key result: the window names the
   KPI. Confirm. The KPI still exists, no longer linked. Repeat by deleting a whole objective.
4. Plan review (only with a plan whose department was added): add a KPI to that department by hand, then Undo the
   department. The window names it. Confirm.
5. As a manager, deleting a template with a running case is still refused, with Archive suggested.

## What to send me after each stage

- What you did, what you expected, what happened.
- A screenshot of anything wrong, and the approximate time (so I can find it in the server log).
- If a page says "Couldn't reach server", first check `https://api.workforceos.online/health`
  answers `{"status":"ok"...}`, and tell me.
