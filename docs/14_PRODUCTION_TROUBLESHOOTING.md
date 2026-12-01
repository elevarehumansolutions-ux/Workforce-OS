# Production Troubleshooting Runbook

Commands for diagnosing problems on the VPS (`/opt/elevare`, Docker Compose, file
`docker-compose.prod.yml`). Each command is followed by a line-by-line explanation of what
it does. Companion to `11_DEPLOYMENT.md` (how the server was built); this file is "something
is broken, what do I run."

All commands are run **on the server**, as the `deploy` user, from `/opt/elevare`:

```bash
cd /opt/elevare
```

Containers: `api` (FastAPI), `celery_worker`, `celery_beat`, `db` (Postgres), `redis`,
`caddy` (HTTPS reverse proxy).

---

## How to read this app's logs (read this first)

- The API logs **every SQL statement** (`sqlalchemy.engine.Engine ... BEGIN (implicit)`, the
  `SELECT`/`INSERT`/`UPDATE`, then `ROLLBACK` or `COMMIT`). So when a request returns 500,
  the failing SQL and the database error are in the log **in the seconds around that
  request**, even if the word "Traceback" never appears.
- Every request logs a JSON line `Request started | request_id=... method=... path=...`.
  The matching access line looks like `"PUT /api/v1/business-dna HTTP/1.1" 500`.
- Log timestamps are **UTC**. Lagos is UTC+1, so 03:00 in Lagos = 02:00 UTC.
- Several requests can run at once, so their log lines interleave. A request's `request_id`
  appears on the "Request started" line, not on every SQL line. Use the **time window**
  method (Section 3) rather than grepping one id.
- The user-facing message "An unexpected error occurred" is deliberately generic. The real
  reason is only ever in these logs.

---

## Reading one request's story (the landmark method)

A single request prints hundreds of lines (every SQL statement, twice: plain text and JSON).
Ignore the JSON copies (lines starting `{"event"`) and read only these landmarks, in order:

| Landmark | Meaning |
|---|---|
| `BEGIN (implicit)` | A database transaction starts. |
| `SELECT set_config('app.current_org_id', ...)` | The tenant (organization) context is set **for this transaction only**. |
| `SELECT ... FROM <table>` | A read. The table name tells you which step of the code is running. |
| `INSERT INTO ...` / `UPDATE ...` | A write. |
| `COMMIT` | The transaction ends and is saved. **The tenant context is gone after this.** |
| `ROLLBACK` | The transaction ends and is discarded (normal at the end of a read; after a failure it means the request errored). |
| `Request failed ... exc_info [...]` | The Python exception. The class and message here are the real cause. |
| `"PUT /api/v1/... 500"` | What the user saw. |

Print only the landmarks for the last few minutes:

```bash
docker compose -f docker-compose.prod.yml logs api --no-log-prefix --since 5m 2>&1 \
  | grep -v '"logger": "sqlalchemy' \
  | grep -E "Engine (BEGIN|COMMIT|ROLLBACK)|set_config\(|^FROM |INSERT INTO|UPDATE |Request failed|HTTP/1\.1\"" \
  | cut -c1-200
```

| Part | What it does |
|---|---|
| `grep -v '"logger": "sqlalchemy'` | Removes the JSON copies of the SQL lines (halves the output). |
| `grep -E "..."` | Keeps only the landmark lines above. `^FROM ` shows which table each query read. |
| `cut -c1-200` | Trims every line to 200 characters. |

**Rules of thumb:**
- Find the `COMMIT`/`ROLLBACK` that ends the request, then read **upward** to the error.
- A `BEGIN (implicit)` with **no `set_config` after it** means queries are running with no
  tenant context. Row-level security then hides every row, so lookups return nothing
  (`None`/empty) rather than raising. This is the signature of a "read after `commit()`" bug.
- An error right after a `SELECT ... FROM x` often means that table/column is missing
  (migration not applied). Compare with `alembic current` vs `alembic heads` (Section 5).

---

## 1. Is everything running?

```bash
docker compose -f docker-compose.prod.yml ps
```

| Part | What it does |
|---|---|
| `docker compose` | Docker's multi-container tool. |
| `-f docker-compose.prod.yml` | Use the production definition file, not the local-dev one. Required on every command. |
| `ps` | List this stack's containers and their state. |

**Healthy:** every row says `Up` (db and redis also `healthy`).
**Bad:** `Restarting` (crash loop, see the logs for the reason), `Exited`, or a missing row.

---

## 2. Latest API log lines

```bash
docker compose -f docker-compose.prod.yml logs api --tail 100
```

| Part | What it does |
|---|---|
| `logs api` | Print the log output of the `api` container only. Swap `api` for `celery_worker`, `celery_beat`, `db`, `redis` or `caddy` to look at those. |
| `--tail 100` | Only the last 100 lines instead of the whole history. |

Add `-f` to follow live (new lines print as they happen; Ctrl+C to stop). Useful: run it,
ask the user to repeat the failing action, watch what appears.

---

## 3. Everything the API logged around a failure (the reliable method)

Use when someone gives you a time. Convert Lagos time to UTC first (subtract 1 hour).

```bash
docker compose -f docker-compose.prod.yml logs api --no-log-prefix \
  --since "2026-10-07T02:00:40Z" --until "2026-10-07T02:00:55Z" 2>&1
```

| Part | What it does |
|---|---|
| `--no-log-prefix` | Drops the `api-1  \|` label at the start of each line, so lines are shorter and easier to read or copy. |
| `--since "...Z"` | Only lines from this moment onward. The trailing `Z` means UTC. **Without the `Z`, Docker reads the time in the server's own timezone, which can silently point at the wrong window and print nothing.** |
| `--until "...Z"` | Only lines before this moment. Together with `--since` this gives a small window (about 15 seconds is plenty for one request). |
| `2>&1` | Docker prints logs on both stdout and stderr. This merges stderr into stdout so everything shows up together and can be piped. |

**What to look for in the output:** the line `"PUT /api/v1/... 500"`, then scan *upward*
for the line before it containing `ERROR`, `ProgrammingError`, `UndefinedColumn`,
`UndefinedTable`, `IntegrityError`, `relation ... does not exist`, `column ... does not
exist`, or a SQL statement followed immediately by `ROLLBACK`. That is the real cause.

**Short versions (use these first, the full window above can be very long):**

```bash
# A. Only the error lines, trimmed (usually 1-5 lines):
docker compose -f docker-compose.prod.yml logs api --no-log-prefix \
  --since "2026-10-07T02:00:40Z" --until "2026-10-07T02:01:00Z" 2>&1 \
  | grep -iE "error|does not exist|rollback" | grep -v " 500 " | head -5 | cut -c1-400

# B. The 15 lines leading up to the FIRST 500:
docker compose -f docker-compose.prod.yml logs api --no-log-prefix \
  --since "2026-10-07T02:00:40Z" --until "2026-10-07T02:01:00Z" 2>&1 \
  | grep -m1 -B15 '" 500 ' | cut -c1-300
```

| Part | What it does |
|---|---|
| `grep -iE "error\|does not exist\|rollback"` | Keep only lines that look like errors (case-insensitive, `\|` = "or"). |
| `grep -v " 500 "` | `-v` inverts: drop the access line that just reports the 500 itself. |
| `head -5` | Keep only the first 5 matching lines. |
| `cut -c1-400` | Trim each line to its first 400 characters so one giant SQL line can't flood the screen. |
| `grep -m1` | Stop after the first match, i.e. the first 500. |
| `-B15` | Also print the 15 lines **before** that match (the failing SQL and error live there). |

To pipe the full window into a file you can paste or share (**check for secrets first**):

```bash
docker compose -f docker-compose.prod.yml logs api --no-log-prefix \
  --since "2026-10-07T02:00:40Z" --until "2026-10-07T02:00:55Z" > /tmp/api-window.log 2>&1
```

`>` writes the output to a file instead of the screen.

---

## 4. Search the logs for one endpoint or one kind of error

```bash
docker compose -f docker-compose.prod.yml logs api --no-log-prefix --since 24h 2>&1 \
  | grep -n -B2 -A5 -iE "business-dna"
```

| Part | What it does |
|---|---|
| `--since 24h` | A relative window: the last 24 hours (`30m`, `2h`, `7d` also work). |
| `\|` | Pipe: send the log text into the next command instead of the screen. |
| `grep` | Print only lines matching a pattern. |
| `-n` | Show the line number of each match. |
| `-B2` / `-A5` | Also show 2 lines **B**efore and 5 lines **A**fter each match. **The dash matters:** `grep A1` (no dash) means "search for the text A1", not "show 1 line after", and was the typo on 2026-10-07. |
| `-i` | Ignore upper/lower case. |
| `-E` | Allow `\|` to mean "or" inside the pattern. |
| `"business-dna"` | The pattern. Change it to any endpoint, e.g. `"auth/login"`. |

Errors of any kind, last hour:

```bash
docker compose -f docker-compose.prod.yml logs api --no-log-prefix --since 1h 2>&1 \
  | grep -n -iE "error|exception|traceback|rollback|does not exist|UndefinedColumn|ProgrammingError|IntegrityError" \
  | tail -60
```

`tail -60` keeps only the last 60 matches so the screen isn't flooded.

---

## 5. Is the database schema behind the code? (migrations)

A very common cause of a sudden 500 after new code ships: the code expects a column or
table that the database doesn't have yet because `alembic upgrade head` wasn't run.

```bash
docker compose -f docker-compose.prod.yml exec -T api alembic current
docker compose -f docker-compose.prod.yml exec -T api alembic heads
```

| Part | What it does |
|---|---|
| `exec` | Run a command **inside an already-running** container (here `api`). |
| `-T` | Don't allocate an interactive terminal. Needed when the command is scripted or piped; harmless otherwise. |
| `alembic current` | The migration revision the **database** is actually at. |
| `alembic heads` | The newest migration revision that exists in the **code**. |

**Both should print the same revision id.** If `current` is older (or empty), the database is
behind the code. That is the bug.

Fix (after reading Section 6, because one migration can refuse to run):

```bash
docker compose -f docker-compose.prod.yml exec -T api alembic upgrade head
```

`upgrade head` applies every missing migration in order, up to the newest. Then restart so
nothing holds stale connections or schedules (Section 9).

If it prints a "multiple heads" error, two migrations branch from the same parent; that is a
code problem to fix in the repo, not a server problem.

---

## 6. Check a specific column or table exists

```bash
docker compose -f docker-compose.prod.yml exec -T db \
  psql -U elevare -d elevare_db -c "\d organizations"
```

| Part | What it does |
|---|---|
| `exec -T db` | Run inside the **database** container. |
| `psql` | Postgres's command-line client. |
| `-U elevare` | Connect as the `elevare` role (the schema-owning superuser; fine for read-only inspection). |
| `-d elevare_db` | Connect to the `elevare_db` database. |
| `-c "..."` | Run this one command and exit. |
| `\d organizations` | psql command: describe the `organizations` table (all columns, types, constraints, indexes, RLS). Change the table name to inspect others. |

Narrow it to one column: add `| grep -i timezone` to the end of the command. No output means
the column does not exist.

List all tables: `-c "\dt"`. List applied migrations: `-c "SELECT * FROM alembic_version;"`.

**Safe pre-check before `alembic upgrade head`:** migration `1f55b227d9d9` refuses to run if
two accounts differ only by email capitalisation. Check first:

```bash
docker compose -f docker-compose.prod.yml exec -T db psql -U elevare -d elevare_db -c \
  "SELECT lower(btrim(email)) AS email, count(*) FROM users GROUP BY 1 HAVING count(*) > 1;"
```

| Part | What it does |
|---|---|
| `lower(btrim(email))` | The email with spaces trimmed and lower-cased, which is how the migration compares them. |
| `GROUP BY 1` | Group rows that normalise to the same address. |
| `HAVING count(*) > 1` | Keep only addresses that appear more than once. |

**Zero rows = safe to migrate.** Any rows = duplicate accounts; fix those first.

---

## 7. Check the app's database role is still restricted (RLS safety)

```bash
docker compose -f docker-compose.prod.yml exec -T db psql -U elevare -d elevare_db -c \
  "SELECT rolname, rolsuper, rolbypassrls FROM pg_roles WHERE rolname LIKE 'elevare%';"
```

Expected: `elevare` is `t`/`t` (migration-only superuser); `elevare_app` is `f`/`f`. If
`elevare_app` ever shows `t` for either, tenant isolation is not being enforced
(`08_DECISIONS.md` 2026-09-17).

---

## 8. Background jobs (emails, AI suggestions, auto-close)

```bash
docker compose -f docker-compose.prod.yml logs celery_worker --no-log-prefix --since 1h 2>&1 | tail -80
docker compose -f docker-compose.prod.yml logs celery_beat --no-log-prefix --since 1h 2>&1 | tail -40
```

- **Emails and AI generation run in the worker, not the API**, so their errors are in
  `celery_worker`'s log.
- `celery_beat` is the scheduler (quarterly review, hourly attendance auto-close). It should
  log "Scheduler: Sending due task ..." lines. Silence for hours means beat is down.
- AI suggestions silently empty? Check the key and recent calls:
  ```bash
  docker compose -f docker-compose.prod.yml logs celery_worker --since 24h 2>&1 | grep -iE "generate_suggestions|anthropic"
  docker compose -f docker-compose.prod.yml exec -T db psql -U elevare -d elevare_db -c \
    "SELECT created_at, purpose, model FROM ai_usage_log ORDER BY created_at DESC LIMIT 10;"
  ```
  No recent `ai_usage_log` rows means no call reached Claude (missing/placeholder
  `ANTHROPIC_API_KEY`, or generation never triggered).

---

## 9. Restarting things

```bash
# Apply a changed .env (a plain `restart` does NOT re-read .env):
docker compose -f docker-compose.prod.yml up -d --force-recreate api celery_worker celery_beat

# Just bounce containers (picks up new migrations/code already on disk, not .env changes):
docker compose -f docker-compose.prod.yml restart api celery_worker celery_beat
```

| Part | What it does |
|---|---|
| `up -d` | Start/refresh containers in the background (`-d` = detached). |
| `--force-recreate` | Destroy and recreate the named containers, so they re-read `.env`. |
| `api celery_worker celery_beat` | Only these three. Never recreate `db` casually. Its data is in a volume and survives, but recreating it is rarely needed. |
| `restart` | Stop and start the same containers without re-reading `.env`. |

After shipping new code or migrations, always restart **all three** app containers: the worker
and beat only learn about new tasks and schedules on start-up.

---

## 10. Quick decision guide

| Symptom | First command | Likely cause |
|---|---|---|
| Whole site down or timing out | Section 1 (`ps`), then `logs caddy` | A container is `Restarting`/`Exited`; for crash loops read `logs api`. Usual cause: `ENVIRONMENT=production` before real email/CORS values (`11_DEPLOYMENT.md`). |
| One endpoint returns 500 | Section 3 (time window) | Look for a SQL/DB error just above the 500. |
| 500 right after a new release | Section 5 (`alembic current` vs `heads`) | Migrations not applied. |
| Login works, one feature 500s | Section 6 (`\d <table>`) | Missing column/table. |
| Emails not arriving | Section 8 (worker log) | Resend key/domain, or worker not restarted. |
| AI suggestions never appear | Section 8 (`ai_usage_log`) | Missing `ANTHROPIC_API_KEY` or no trigger fired. |
| Scheduled jobs not running | `logs celery_beat` | Beat down or not restarted after deploy. |

---

## 11. Reset a test organization so onboarding starts afresh (destructive)

Use on a **test/demo** organization only. Keeps the organization row, the user and the
owner's membership; deletes everything else the organization owns (plan, departments, roles,
people, OKRs, KPIs, tasks, workflows, scores, Business DNA) and blanks the company name.
Steps: back up, dry-run with `ROLLBACK`, then run again with `COMMIT`.

**Why this order.** Foreign keys point child to parent (a KPI points at a key result, a key
result at an objective, an objective at a department), so children are deleted first.
Three self-references are set to NULL first (`departments.head_employee_id`,
`positions.reports_to_position_id`, `employees.manager_id`), or the delete is blocked by its
own rows. `audit_log` and `ai_usage_log` are left alone (history, may be append-only).

**Where the onboarding position lives.** In the browser (`localStorage` key
`wos_onboarding_progress`), not on the server. After the reset, open
`/onboarding/business-dna` directly. Saving Business DNA triggers the first plan only when
the organization has no `blueprint_items`, which is what the reset guarantees.

Backup first: `docker compose -f docker-compose.prod.yml exec -T db pg_dump -U elevare elevare_db > backup_before_reset.sql`.

Save as `reset_org.sql` (replace `ORG-ID`; end with `ROLLBACK;` for the dry run, `COMMIT;` for real):

```sql
BEGIN;
SELECT set_config('app.current_org_id', 'ORG-ID', true);
UPDATE departments SET head_employee_id = NULL;
UPDATE positions SET reports_to_position_id = NULL;
UPDATE employees SET manager_id = NULL;
DELETE FROM task_blocks;
DELETE FROM tasks;
DELETE FROM workflow_instances;
DELETE FROM workflow_steps;
DELETE FROM workflow_templates;
DELETE FROM attendance_records;
DELETE FROM employee_kpi_scores;
DELETE FROM kpi_scores;
DELETE FROM department_scores;
DELETE FROM executive_summaries;
DELETE FROM ai_suggestions;
DELETE FROM blueprint_items;
DELETE FROM kpis;
DELETE FROM key_results;
DELETE FROM okrs;
DELETE FROM invites;
DELETE FROM employees;
DELETE FROM positions;
DELETE FROM departments;
DELETE FROM locations;
DELETE FROM notifications;
DELETE FROM business_dna_core_values;
DELETE FROM business_dna;
UPDATE organizations SET name = NULL WHERE id = 'ORG-ID';
SELECT (SELECT count(*) FROM blueprint_items) AS blueprint,
       (SELECT count(*) FROM departments) AS departments,
       (SELECT count(*) FROM employees) AS employees,
       (SELECT count(*) FROM memberships) AS memberships;
ROLLBACK;
```

Run: `docker compose -f docker-compose.prod.yml exec -T db psql -U elevare -d elevare_db -v ON_ERROR_STOP=1 < reset_org.sql`
(`-v ON_ERROR_STOP=1` stops at the first error so nothing half-applies; `<` feeds the file in).
If other team members exist, their memberships/users are untouched; only their employee rows go.

---

## 12. Test scoring without waiting three months (test companies only)

Scoring works in fiscal quarters, and a quarter only closes when a night runs after it ended. The
helper `backend/scripts/admin/stage9_time_helper.py` runs the REAL nightly job as if it were another
date. It does not change the company; it only changes the "now" the job uses.

Step 1: find the company's id and exact name (the helper asks for both so it can never be pointed
at a real customer by accident):

```
docker compose -f docker-compose.prod.yml exec -T db psql -U elevare -d elevare_db -c "SELECT id, name FROM organizations;"
```
`exec -T db` runs a command inside the database container (`-T` = no terminal, needed when
scripting); `psql -U elevare -d elevare_db` opens the database as the `elevare` user; `-c` runs the one
query and exits. Copy the id and the name of the TEST company (for example `Zenith Test Ltd`).

Step 2: see where the company stands (read-only):

```
docker compose -f docker-compose.prod.yml exec -T api python scripts/admin/stage9_time_helper.py show --org <id> --name "Zenith Test Ltd"
```
It prints the company's fiscal year start month, and for the previous and the current quarter how
many department rows exist and how many are **frozen** (closed for good).

Step 3: close the quarter that contains the tasks you made (their deadlines are in November 2026,
so that is Q4 2026, which ends on 31 December; pretend it is 2 January 2027):

```
docker compose -f docker-compose.prod.yml exec -T api python scripts/admin/stage9_time_helper.py run --org <id> --name "Zenith Test Ltd" --on 2027-01-02
```
It prints `{'closed_previous_period': True}`. Now open Performance, the department summary, the
leaderboard and the company view and pick the quarter 2026-10-01 to 2026-12-31: the numbers are final.
On the first night of the new quarter HR administrators also get the KPI-weight reminder for any
department with weights below 100 (Notifications).

Step 3b: write the summary text for that date. The written summary on Company performance is NOT made
by the nightly job; a separate weekly job (Mondays 03:00 UTC) writes it, so after `run` it still shows an
older text. This runs that weekly job as if it were the given date, for the test company only:

```
docker compose -f docker-compose.prod.yml exec -T api python scripts/admin/stage9_time_helper.py summary --org <id> --name "Zenith Test Ltd" --on 2027-01-04
```
`summary` is the helper's command name; `--org` and `--name` are the same safety pair as before (the name
must match the company exactly or nothing happens); `--on 2027-01-04` is the pretend date (use a date
AFTER the quarter ended to get its FINAL summary, written once and frozen, plus this week's "so far" one).
It asks the AI model to write the text, so it takes a few seconds. It prints `{'final': ..., 'current':
...}`: what happened in each of the two steps. Reading the evidence: open Company performance; the box
should say "Final for this quarter" and "written ...", and its numbers should match the page. If the text
still looks old, run `run` first (the summary describes the saved scores) and check that the quarter is
closed. Rule to remember: **a saved text can be older than the numbers beside it; always look at the
"written" date.**

Step 4: to add more data and close the quarter again, re-open it (only the "frozen" marks are cleared;
nothing is deleted; manual KPI results you typed in are never touched), then run step 3 again.
**Re-opening needs the DATABASE OWNER, not the helper** (see the 2026-11-18 incident below): the app
connects as the restricted `elevare_app` role and the database refuses any change to a frozen row,
including clearing its mark, unless the table's lock (a trigger) is switched off by the table owner.
Run this through `psql -U elevare` (the owner), the same way as the other queries in this guide; it
needs no company id because it looks the company up by name (change the name and the date):

```
docker compose -f docker-compose.prod.yml exec -T db psql -U elevare -d elevare_db <<'SQL'
BEGIN;
ALTER TABLE employee_kpi_scores DISABLE TRIGGER freeze_finalized_rows;
UPDATE employee_kpi_scores SET finalized_at = NULL WHERE period_start = '2026-10-01'
  AND organization_id = (SELECT id FROM organizations WHERE name = 'HNEXUS Technologies');
ALTER TABLE employee_kpi_scores ENABLE TRIGGER freeze_finalized_rows;
ALTER TABLE department_scores DISABLE TRIGGER freeze_finalized_rows;
UPDATE department_scores SET finalized_at = NULL WHERE period_start = '2026-10-01'
  AND organization_id = (SELECT id FROM organizations WHERE name = 'HNEXUS Technologies');
ALTER TABLE department_scores ENABLE TRIGGER freeze_finalized_rows;
ALTER TABLE executive_summaries DISABLE TRIGGER freeze_finalized_rows;
UPDATE executive_summaries SET finalized_at = NULL WHERE period_start = '2026-10-01'
  AND organization_id = (SELECT id FROM organizations WHERE name = 'HNEXUS Technologies');
ALTER TABLE executive_summaries ENABLE TRIGGER freeze_finalized_rows;
COMMIT;
SQL
```
Line by line: `<<'SQL' ... SQL` feeds the lines between to psql as one script (the quotes stop the shell
touching them). `BEGIN; ... COMMIT;` makes it all-or-nothing: if any line fails, nothing is kept, the
lock included. For each of the three tables: `DISABLE TRIGGER freeze_finalized_rows` switches the
freeze lock off, the `UPDATE ... SET finalized_at = NULL` clears the "frozen" mark for that company and
quarter only (`period_start` is the quarter's first day), and `ENABLE TRIGGER` puts the lock straight
back. Expect `UPDATE n` lines (n = rows re-opened) and `COMMIT`. To check the lock is on afterwards:
`SELECT tgrelid::regclass, tgenabled FROM pg_trigger WHERE tgname = 'freeze_finalized_rows';` should show
`O` (enabled) for all three tables. The helper's own `unfreeze` command now only prints this SQL with
the company id filled in.
Reading the evidence: `show` after step 3 should say `1 frozen`-or-more department rows for the closed
quarter and `0 frozen` for the current one. If `run` prints `closed_previous_period: False`, the quarter
was already frozen (run `unfreeze` first), or the company was created after that quarter ended.
Rule to remember: **the job is safe to run twice; a frozen quarter is never rewritten**, which is why
`unfreeze` exists.

---

## 13. Bring back a company its owner deleted (archived)
**Normally the owner does this themselves** (since 2026-11-14): "Your companies" > "Deleted companies" > Restore.
Use the SQL below only when the owner cannot (for example their own account is gone, or support is asked to).
Deleting a company never erases it: it stamps `organizations.archived_at`, and stamps every membership's
`deactivated_at` with the SAME instant (`04_DATABASE.md`). So restoring is the reverse, in one transaction.
Run it as the database owner (`-U elevare`), the same way as section 11; the app's own role cannot see across companies.

```sql
BEGIN;

-- 1. Which companies are archived, and when? Pick the id to restore.
SELECT id, name, archived_at FROM organizations WHERE archived_at IS NOT NULL;

-- 2. Give access back to exactly the people who lost it BECAUSE of the deletion (replace the id twice).
UPDATE memberships
   SET deactivated_at = NULL
 WHERE organization_id = '<company id>'
   AND deactivated_at = (SELECT archived_at FROM organizations WHERE id = '<company id>');

-- 3. Make the company live again.
UPDATE organizations SET archived_at = NULL WHERE id = '<company id>';

COMMIT;
```

Line by line:
- `BEGIN; ... COMMIT;` makes the three statements all-or-nothing. Change `COMMIT` to `ROLLBACK` to rehearse.
- Step 1 only reads; it shows the company's name so you do not restore the wrong one.
- Step 2 matches `deactivated_at` to the company's own `archived_at`. Anyone an HR administrator had deactivated
  EARLIER has a different time, so they correctly stay deactivated. Without that condition you would reopen
  access for people who were removed on purpose.
- Step 3 last, so the company is never live with nobody in it.
- Not restored: invites that were waiting (they were marked used), so send them again. The owner's other
  companies are untouched, so they just open "Switch company".
- Check afterwards: the owner's name menu shows "Switch company (N)" again, and the restored company opens.

### After 30 days: the company is erased for good (2026-11-14)
A daily job (`purge-deleted-companies`, 04:00 UTC, `auth/purge_tasks.py`) erases every company that was deleted
more than 30 days ago, with everything in it. **After that the SQL above cannot bring it back: the rows are gone.**
Look before you restore anything old: if the company is no longer in the first query, it has been purged.

What was deleted, what is due, and whether the job ran:

```bash
# 1. Deleted companies waiting, and the day each will be erased (read only).
docker compose -f docker-compose.prod.yml exec -T db psql -U elevare -d elevare_db -c \
  "SELECT id, name, archived_at, archived_at + interval '30 days' AS erased_on
   FROM organizations WHERE archived_at IS NOT NULL ORDER BY archived_at;"

# 2. Did the job erase anything? One line per company, with how many rows went.
docker compose -f docker-compose.prod.yml logs celery_worker --no-log-prefix --since 48h 2>&1 \
  | grep "Deleted company erased"

# 3. Run the daily scan now, instead of waiting for 04:00 (it only touches companies already 30 days old).
docker compose -f docker-compose.prod.yml exec -T celery_worker \
  celery -A app.core.celery_app call app.modules.auth.purge_tasks.purge_scan
```

Line by line:
- Query 1 filters on `archived_at IS NOT NULL` (that is what "deleted" means) and adds 30 days to show the erase day.
  Run it as `-U elevare` (the owner), the app's own role cannot see across companies.
- Command 2: `logs ... --since 48h` is the worker's recent output; `--no-log-prefix` drops the container name;
  `grep "Deleted company erased"` keeps only the purge line. No line after a company passed its erase day means
  the job did not run (is `celery_beat` up? section 8) or it failed (see "A failed erase" below).
- Command 3: `celery ... call <task name>` queues the scan once, now. The scan finds the due companies and queues one
  erase job for each; their lines then show up in command 2.
- A failed erase: `logs celery_worker ... | grep -B5 -A15 purge_organization`. The usual cause is a NEW table with a
  foreign key the purge could not order. Then the message is "Unknown loop between tables, refusing to purge" and
  **nothing was deleted** (the whole company is one transaction), so nothing is lost; the order logic
  (`auth/purge.py`, `KNOWN_LOOP`) needs updating.
- The job erases only rows that carry the company's id. People's own login accounts stay.

---

## 14. Test the attendance auto-close without waiting for midnight (test companies only)
The job (`auto_close_attendance`, five past every hour) closes any record that clocked in before the company's most
recent midnight (Lagos time by default). To test it today, make a clock-in look like it happened yesterday, then run the
job. Run these as the database owner (`-U elevare`, like sections 11 to 13), and only for a TEST company's employee.

```bash
# 1. Who is clocked in right now (read only)? Copy the id of the test employee's open record.
docker compose -f docker-compose.prod.yml exec -T db psql -U elevare -d elevare_db -c \
  "SELECT a.id, e.first_name, e.last_name, a.clock_in_at
   FROM attendance_records a JOIN employees e ON e.id = a.employee_id
   WHERE a.clock_out_at IS NULL;"

# 2. Move that clock-in back one day.
docker compose -f docker-compose.prod.yml exec -T db psql -U elevare -d elevare_db -c \
  "UPDATE attendance_records SET clock_in_at = clock_in_at - interval '1 day'
   WHERE id = '<paste the id>' AND clock_out_at IS NULL RETURNING id, clock_in_at;"

# 3. Run the hourly job now.
docker compose -f docker-compose.prod.yml exec -T celery_worker \
  celery -A app.core.celery_app call app.modules.attendance.tasks.auto_close_attendance

# 4. Did it close? (give it about 10 seconds)
docker compose -f docker-compose.prod.yml logs celery_worker --no-log-prefix --since 5m 2>&1 \
  | grep "Attendance auto-closed"
```

Line by line:
- Query 1 lists open records only (`clock_out_at IS NULL`: nobody has clocked out). There is at most one per person.
- Command 2 subtracts one day from the clock-in. `AND clock_out_at IS NULL` stops it touching a finished record, and
  `RETURNING` prints the row so you can see it changed. You must see exactly one row.
- Command 3 queues the same job the scheduler runs. It prints only a task id: it means "queued", not "done".
- Command 4 keeps the one log line the job writes when it closes something (`closed_count`). No line means nothing was
  past midnight yet (the move was not applied, or the company's timezone puts its midnight later) or the worker is down.
- In the app: the record is closed by "system" and the employee gets a notification. Their next clock-in works normally.

---

## 15. Database backups (and proving one restores)

Two scripts in `backend/scripts/backup/`. Run as `deploy` on the server.

**Take one now**
```bash
cd /opt/elevare
sh backend/scripts/backup/backup_db.sh
ls -lh ~/backups
```
- `sh <script>` runs it. Success prints `backup written: .../elevare_<date>_<time>.dump (size)`.
- `ls -lh` lists the folder with readable sizes. Look for `-rw-------` (only you can read it) and a size that is
  not near zero and grows slowly over time. A sudden drop in size is the thing to question.

**What the script does, line by line**
- `set -eu`: stop at the first failed command or missing variable, instead of carrying on with a bad file.
- `umask 077`: new files are private to this user; a backup holds every customer's data.
- `docker compose ... exec -T db pg_dump -U elevare -d elevare_db --format=custom > file.part`: run `pg_dump`
  inside the `db` container as the owner (`elevare`, which sees every company; the app role would not); `-T` means
  no terminal, so the output can be redirected; `custom` format is compressed and restorable with `pg_restore`.
- `pg_restore --list < file.part`: only reads the file's table of contents; it fails on a damaged or empty file.
- `mv file.part file`: the final name appears only for a good backup.
- `find ... -mtime +14 -delete`: remove backups older than 14 days, after the new one succeeded.

**Prove it restores** (do this once now, then monthly)
```bash
sh backend/scripts/backup/check_restore.sh "$(ls ~/backups/elevare_*.dump | tail -1)"
```
- `ls ... | tail -1`: file names start with the date, so the last one listed is the newest.
- The script creates the database `elevare_restore_check`, loads the backup into it, counts companies, users,
  employees and tasks there and in the live database, then drops it (`trap ... EXIT` drops it even on an error).
  The live database is only read.
- Good: two similar tables of counts and `RESTORE OK`. Bad: an error from `pg_restore`, or counts of 0 where the
  live table has rows.

**Run it every night.** First make sure the scheduler itself is running (on 2026-12-01 it was `inactive`):
```bash
systemctl is-active cron                          # should print: active
sudo systemctl enable --now cron                  # start it now, and after every reboot
systemctl status cron --no-pager | head -5        # look for "active (running)" and "enabled"
```
- `is-active` only asks. `enable` means "start at boot", `--now` also starts it immediately; `sudo` because it is a
  system service. `--no-pager` prints straight out; `head -5` keeps the first five lines.
- **Rule to remember:** a saved crontab line does nothing if cron is not running, and nothing says so. Check the
  service, then check the log the next day.

Then:
```bash
crontab -e
```
add this one line, save, then check it with `crontab -l`:
```
30 1 * * * /bin/sh /opt/elevare/backend/scripts/backup/backup_db.sh >> /home/deploy/backups/backup.log 2>&1
```
- `30 1 * * *`: minute 30, hour 1, every day (server time), before the 02:00 jobs.
- `>> ... backup.log 2>&1`: append both normal output and errors to a log (the folder exists after the first manual run).
- Next morning: `tail -3 ~/backups/backup.log` should show a `backup written` line dated today.

**Keep a copy off the server** (a lost or broken server takes its own backups with it). From your laptop, weekly:
```bash
mkdir -p ~/elevare-backups && chmod 700 ~/elevare-backups
scp "deploy@<server-ip>:backups/elevare_*.dump" ~/elevare-backups/
```
- `scp` copies files over SSH; the quotes make the `*` expand on the server, not on your laptop.
- `chmod 700`: only you can open the folder. It holds real customer data; do not put it in a shared drive.

**Restoring after a real loss** replaces live data, so stop and plan it first. On a NEW server the `elevare_app`
role must be created (`scripts/db/provision_app_role.sql`) before `pg_restore`.

**Login limits ("Too many attempts"):** counters live in Redis and expire on their own (15 minutes or 1 hour). To
clear them all in an emergency:
```bash
docker compose -f docker-compose.prod.yml exec -T redis sh -c 'redis-cli --scan --pattern "ratelimit:*" | xargs -r redis-cli del'
```
`--scan --pattern` lists only the limit counters; `xargs -r redis-cli del` deletes them, and does nothing when
there are none. In the api log, `Rate limit reached` shows which action; `Rate limit check failed` means Redis was
unreachable and requests were let through.

## Incident log

### 2026-12-01: the server's scheduler was switched off
- **Symptom:** none; found while setting up the nightly backup. `systemctl is-active cron` printed `inactive`.
- **Cause:** not established; the cron service was not running on the VPS (nothing had needed it before).
- **How it was found:** checking the service before trusting a crontab line.
- **Why it was missed:** the app's own schedules run in Celery Beat, so nothing depended on cron.
- **Fix:** `sudo systemctl enable --now cron`. **Not run yet** (2026-12-01): the `sudo` password for `deploy`
  was not to hand. Until then there is no nightly backup; run `backup_db.sh` by hand (section 15, no `sudo`
  needed), at least before every deploy.
- **Rule:** after scheduling anything, check the scheduler is active, then check the log after the first run.

### 2026-11-18: the helper's `unfreeze` did nothing, so a re-opened quarter was still frozen (found by Emmanuel)

- **Symptom:** after "unfreeze", saving a KPI result did not change the department's goals number
  (86.97 stayed). A query showed `department_scores.finalized_at = 2027-01-02 01:00:00+00`: the quarter
  was still frozen, so the refresh (correctly) refused to rewrite it. The KPI result itself had saved.
- **First hypotheses (wrong):** the api was not redeployed (ruled out: `grep -c register_scoring_listeners
  app/main.py` printed 2); the screen sent a different period (ruled out: it asks the server for the
  current quarter).
- **Cause (confirmed):** the helper's `unfreeze` ran an UPDATE to clear `finalized_at`. A database
  trigger refuses ANY change to a frozen row, including that one (there was even a test asserting it),
  and only the table owner can switch the trigger off. The app, and so the helper, connects as the
  restricted `elevare_app` role on purpose. The command could never work; it was documented without
  ever being run.
- **How it was found:** two read-only queries side by side: `kpi_scores` showed the NEW result (60), but
  `department_scores` showed the OLD number AND a filled `finalized_at`. Pattern to remember: **new
  input saved + old derived number + a `finalized_at` that is set = the row is frozen, not stale.**
- **Why it was missed:** nothing ran `unfreeze` in a test, and the command was never tried live before
  Stage 9.
- **Fix:** Step 4 above (SQL as the database owner); the helper's `unfreeze` only prints it; a test
  checks the printed SQL and that the helper changes nothing.
- **Rule to remember:** a helper that runs inside the app container has the app's limits; anything the
  database protects from the app (frozen rows, RLS) must be done as the owner through `psql -U elevare`.

### 2026-10-07: `PUT /api/v1/business-dna` returns 500 (reported by Uche)

- **Report:** three 500s ("An unexpected error occurred") from `umbonuike@gmail.com`, about
  03:00 Lagos (02:00 UTC) on 2026-10-07, request bodies matched `BusinessDNAUpsertRequest`.
  Login and `GET /auth/me` worked.
- **First hypothesis (wrong):** migrations (`timezone` / `organization_name` columns) not
  applied on the VPS. Ruled out: the log showed `SELECT organizations.timezone` running fine.
- **Cause (confirmed):** `PUT /business-dna` committed, then re-read the organization and core
  values. The tenant context (`set_config('app.current_org_id', ..., true)`) is
  transaction-local, so it is gone after `commit()`; row-level security then hid the
  `organizations` row, `get_organization_by_id` returned `None`, and `organization.name`
  raised `AttributeError: 'NoneType' object has no attribute 'name'`. The save itself had
  already committed (the `business_dna` row existed, `updated_at` 02:00:41Z, the first
  attempt). Core values were also silently returned empty for the same reason.
- **How it was found:** the error lines (Section 3, short version A) showed
  `AttributeError ... 'name'` straight after a `ROLLBACK`; the landmark method (above) showed
  a `BEGIN (implicit)` after the `COMMIT` with no `set_config`, i.e. a query running with no
  tenant context. A real PUT from the author's own account reproduced it.
- **Why tests missed it:** the test session runs inside one outer transaction, so `commit()`
  never ends it and the tenant setting survives. Regression tests now simulate a real commit
  (`commit_like_production` in `tests/conftest.py`).
- **Same bug, found in the audit:** `POST /memberships` read the organization after commit, so
  invite emails silently lost the company name (no crash). Fixed the same way. No other
  commit in the app reads tenant data afterwards; the remaining post-commit reads touch only
  `users` and `invites`, which have no RLS.
- **Fix:** branch `fix/business-dna-put-rls-context`: read everything and build the response
  *before* `commit()`. Production keeps the bug until that branch is merged to `main` and
  deployed.
- **Rule to remember:** never read tenant data after `commit()` in a request. If a query must
  follow a commit, set `app.current_org_id` again first.
- **Status:** fixed on the branch, awaiting merge and deploy.

### 2026-10-22: the app says "Couldn't reach server" (the VPS bill was unpaid)

- **Report:** right after merging the AI-blueprint work, the frontend showed "Couldn't reach
  server". The first suspicion was the deploy that the merge triggers.
- **Check from outside first (no server login needed).** From any laptop:
  ```bash
  curl -sS -m 15 -o /dev/null -w "http=%{http_code}\n" https://api.workforceos.online/health
  getent hosts api.workforceos.online
  ```
  | Part | What it does |
  |---|---|
  | `-sS` | Silent, but still print an error if the request fails. |
  | `-m 15` | Give up after 15 seconds, so a dead server does not hang the command. |
  | `-o /dev/null` | Throw the response body away. |
  | `-w "http=%{http_code}\n"` | Print only the HTTP status code (`000` means it never connected). |
  | `getent hosts` | Shows which IP the domain points to (so you know which machine you are testing). |
- **What the evidence said, and how to read it.** The frontend (Vercel, `workforceos.online`)
  answered, so the problem was not the frontend. The API domain **refused** the connection on
  ports 443 and 80 within 0.3 s, while SSH (port 22) was open. *Refused fast* is not the same
  as *timed out*: a refusal means the machine answered but nothing listens on that port (here
  Caddy, the only program on 80/443); a timeout means the machine or network is unreachable.
  Pattern to remember: **"Couldn't reach server" in the app = the browser got no answer at
  all**, so check the network path (DNS, ports, the VPS itself) before reading API logs.
- **First guess and why it was only a guess:** "the deploy left Caddy down" (two merges close
  together can make two deploys fight over the containers). It fitted the symptom but nothing
  proved it; the user then reported the real cause.
- **Cause:** the InterServer VPS had not been paid for, so the provider had stopped serving it
  (SSH still answered, which a plain "powered off" server would not do: a partly suspended
  account looks like this).
- **Why it was missed:** nothing on the project warns when the hosting bill is due. The code,
  CI and the deploy were all fine.
- **Fix:** pay InterServer and make sure the VPS is on. Then re-check with the `curl` above.
  If `ps` shows containers `Exited`, run `docker compose -f docker-compose.prod.yml up -d`
  (starts what is stopped, rebuilds nothing). If the GitHub "CD" run after a merge failed
  because the server was unreachable, re-run it once the server answers: it pulls the code,
  rebuilds, applies migrations (including `e3de7830b474`) and restarts the worker.
- **Second cause, found after paying (same day): the DEV stack was running instead of the
  production one.** `docker compose ps` showed `api` published on `0.0.0.0:8000`, `db` on
  `0.0.0.0:5432`, `redis` on `0.0.0.0:6380` and **no `caddy` row**. `docker-compose.prod.yml`
  publishes only Caddy's 80 and 443 and nothing for api/db/redis, so containers with those
  ports can only have been created from the dev file (`docker-compose.yml`), which is what a
  plain `docker compose up -d` (no `-f docker-compose.prod.yml`) uses. A port check from
  outside confirmed 8000, 5432 and 6380 were OPEN to the internet and 80/443 closed.
  *How to read this:* the PORTS column of `ps` is the quickest way to tell which compose file
  a container came from. In production only `caddy` may show `0.0.0.0:`.
  Why it matters: Postgres and an **unauthenticated Redis** were reachable by anyone.
  Fix: `docker compose -f docker-compose.prod.yml up -d --build --force-recreate` (the same
  command the deploy runs), then check `ps` shows caddy and no `0.0.0.0:` on api/db/redis, and
  that `curl https://api.workforceos.online/health` answers.
- **Rule to remember (the `-f` rule):** on this server EVERY compose command needs
  `-f docker-compose.prod.yml`. Forgetting it does not error: it quietly starts the dev stack.
  Consider `alias dc='docker compose -f docker-compose.prod.yml'` in the deploy user's profile.
- **Rule to remember:** when the whole API is unreachable, ask three questions in order before
  touching code: (1) is the bill paid and the VPS on, (2) does the domain still point at the
  right IP, (3) is Caddy running (`ps`). Also set a calendar reminder for the VPS renewal date.

### 2026-11-13: changing a teammate's access level shows a 500, but the change is saved

- **Report (Emmanuel, live testing):** choosing Manager or Employee for a person in Team
  Management showed a 500 error. After a reload the new role was there.
- **Symptom pattern to remember:** *an error, yet the change is saved after reload*. That means
  the failure happens AFTER the `COMMIT`, not before it.
- **Cause (reproduced by a test):** `PATCH /memberships/{id}` committed and then called
  `db.refresh(updated, attribute_names=["user"])` to build the reply. The tenant setting
  (`app.current_org_id`, set with `set_config(..., true)`) lives only until the commit, and
  `memberships` has row-level security, so the re-read found no row and SQLAlchemy raised
  `InvalidRequestError: Could not refresh instance '<Membership ...>'`. This is the same family as the
  2026-10-07 `PUT /business-dna` incident.
- **How it was found:** the first hypothesis came straight from the symptom pattern above and
  the incident log. The proof was a test using `commit_like_production` (`tests/conftest.py`),
  which makes the test database forget the tenant setting on commit like the real one does. It
  failed with exactly that error. On the server the same error line would sit just above the
  `"PATCH /api/v1/memberships/... 500"` access line, after a `COMMIT`.
- **Why it was missed:** the ordinary tests run inside one outer transaction, so a commit never
  ends it and the tenant setting survives. Only a test with `commit_like_production` sees it.
- **Fix:** `update_membership` in `tenancy_identity/router.py` now loads the user and builds the
  response BEFORE `commit()`. Test: `tests/memberships/test_role_change_commit_context.py`. A search
  of every router found no other read after a commit.
- **Rule to remember (second time):** never read anything tenant-scoped after `commit()`. Build
  the reply first, commit last. Any new endpoint that returns data should get a test with
  `commit_like_production`.
