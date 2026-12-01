# Security

Consolidates security decisions already made across `08_DECISIONS.md`, `03_ARCHITECTURE.md`, and `05_API_DESIGN.md`, plus a few baseline items not yet written down anywhere.

## Multi-tenant isolation: two independent layers

- **Row-Level Security** (`08_DECISIONS.md`, 2026-09-04) is the database-enforced tenant boundary, `organization_id = current_setting('app.current_org_id')` on every tenant-scoped table. This is what defends against the single most common way multi-tenant SaaS actually gets breached, Broken Access Control (OWASP Top 10, #1 in the 2021 list), a forgotten `WHERE organization_id = ...` in application code.
- **Application-level authorization** handles everything RLS deliberately doesn't know about, department-level permissions, role checks, e.g. a Manager reading another department's tasks within the same org. See `03_ARCHITECTURE.md` request lifecycle for how both apply to the same query.

## The RLS-bypass role (added 2026-09-07, detail for the mention already in `08_DECISIONS.md`)

**Important distinction, easy to conflate:** `HR Administrator` and `Business Executive` are roles *inside one customer's organization* — they only ever need to see their own company's data, and RLS scoped to their own `organization_id` fully serves them. This section is not about them, nothing here changes their dashboards. It's about `System Administrator`, Elevare's own platform-level role, the only case that legitimately needs to see across every customer (e.g. billing status).

- A **separate Postgres role** (e.g. `elevare_platform_admin`) carries the `BYPASSRLS` attribute. The main application role, the one the FastAPI web app, Celery worker, and Celery Beat all use for every regular request, never has it, and never should. If the one role the whole product runs on could bypass RLS, RLS would provide zero protection against a bug in the application's own authorization code, the entire point of RLS is that it holds even when application code has a mistake in it.
- Its credential is stored separately from the main application database credential, never in the same `.env` the app containers read from.
- It's invoked only from standalone internal scripts (`scripts/admin/`), never exposed as an HTTP endpoint. No network-reachable path ever carries this level of access.
- Every invocation writes an entry to `audit_log` (actor, action, timestamp), the same accountability every other mutating action in the system already gets.

## Narrow cross-tenant reads for background jobs (added 2026-10-02, formalising a pattern first used 2026-09-28)

A scheduled job has no tenant to start from, so it can't ask "which organizations need work?" under RLS. Rather than give the app role `BYPASSRLS` (see above), each such question gets one **`SECURITY DEFINER` SQL function**: it runs as the schema-owning role RLS already exempts, `elevare_app` is granted `EXECUTE` on that function only, and it returns the bare minimum. Everything after the discovery step happens per organization, under that organization's own RLS context. `rolbypassrls` and `rolsuper` stay `false` for the app role, verified directly (and asserted in `tests/attendance/test_attendance_auto_close.py`). Every function must `SET search_path = pg_catalog, public`.

| Function | Used by | Reveals |
|---|---|---|
| `organization_fiscal_months_for_quarterly_review()` | Quarterly Objective Review Beat job | every organization's id and `fiscal_year_start_month` |
| `organizations_with_open_attendance()` | Attendance auto-close Beat job | id and `timezone` of each organization with at least one open attendance record; no employee, time or count |
| `organizations_needing_task_scan()` | Task scan Beat job (added 2026-10-08 as `organizations_with_unannounced_overdue_tasks()`, decision in `08_DECISIONS.md` 2026-10-08; made block-aware by migration `a3d9e61c7b25`; **replaced and renamed** by migration `b8e24f6a1c93` on 2026-10-09 when the scan also began handing over an offboarded employee's tasks; still the Task module's one function, not an extra one) | only the id of each organization that has an open task that is overdue and not yet announced, or that is assigned to an offboarded employee; no task, person or count |

| `organizations_needing_scoring()` | Scoring nightly Beat job (M12 slice D, migration `fc24c1890470`, added 2026-10-22 with the user's approval, decision in `08_DECISIONS.md` 2026-10-22) | only the ids of organizations that have at least one non-deleted KPI or at least one non-deleted task with a deadline; no name, count, date or score. **Stricter than the three above:** `EXECUTE` is revoked from `PUBLIC` and granted to `elevare_app` only |

**Hardening note found 2026-10-22 (not changed, for the user to decide):** the three older functions above never revoked `EXECUTE` from `PUBLIC`, which Postgres grants by default, so "granted to `elevare_app` only" was not literally true for them: any database role could call them. Today the dev database has only two roles (`elevare`, `elevare_app`) and each function reveals only organization ids (and a fiscal month or timezone), so the practical exposure is small. A one-line migration (`REVOKE EXECUTE ... FROM PUBLIC` on each) would make them match the new one; their migrations are finished and deployed, so this needs the user's go-ahead.

Adding another one is a deliberate decision to log in `08_DECISIONS.md`, not a convenience.

## Provisioning a new environment (added 2026-09-17, after the M2 RLS-enforcement gap)

Role creation is manual, per-environment infrastructure work — it does not run automatically via Alembic or on deploy. Before pointing the app at a new Postgres database (staging, production, or any fresh dev instance), whoever owns that database must:

1. **Run `backend/scripts/db/provision_app_role.sql`.** Creates `elevare_app` — the ordinary, non-superuser, non-`BYPASSRLS` role the live app (FastAPI, Celery worker, Celery Beat) actually connects as. Without this, `DATABASE_URL` has nothing valid to point at except the schema-owning superuser, which silently bypasses every RLS policy in the system (this exact gap shipped undetected through all of M1 and part of M2 — see the 2026-09-17 entries in `08_DECISIONS.md`).
2. **Generate a real password for `elevare_app`** and set `DATABASE_URL` to use it. Never reuse the script's dev placeholder (`elevare_app_dev`).
3. **Point `MIGRATION_DATABASE_URL`** at the schema-owning superuser (the database's own master/admin credential) — this is Alembic's only consumer; the live app never reads it.
4. **Run `backend/scripts/admin/provision_platform_admin_role.sql` only once the internal admin tooling that needs it actually exists** — it deliberately carries `BYPASSRLS`, for cross-tenant support/ops scripts, never for the live app. No urgency to provision it ahead of that tooling being built.
5. **If provisioned:** generate a real password for `elevare_platform_admin` too, and store its connection string in that environment's own `scripts/admin/.env.admin` (or equivalent secrets store) — never in the same place `DATABASE_URL` lives, and never readable by the FastAPI/Celery processes.
6. **Verify, don't assume:** confirm the roles actually landed as intended — `SELECT rolname, rolsuper, rolbypassrls FROM pg_roles WHERE rolname LIKE 'elevare%';` should show `elevare` (or the environment's master user) with both `t`, and `elevare_app` with both `f`. This is what caught the M1 gap in the first place — the script having run isn't proof by itself.

## Auth tokens

Short-lived JWT (org + role baked in) plus a refresh token that re-validates the live membership on every use. Full reasoning and the explicitly-deferred instant-revocation gap are in `03_ARCHITECTURE.md`, not repeated here.

## Passwords

`users.password_hash` stores a salted hash (bcrypt or argon2, not reversible encryption). Never logged, never returned in any API response, not even to the user who owns it.

## Injection

SQLAlchemy's parameterized queries are the default for all database access, no raw string-interpolated SQL. This is table stakes, not a design decision, but worth stating so it isn't accidentally violated by a future raw query for a "quick" report.

## Secrets

Never committed to the repo. `.env` (and any MCP config carrying live credentials, e.g. `.mcp.json`) stay in `.gitignore`. Any credential that's ever been exposed outside its intended storage, pasted in a chat, screenshotted, logged, gets rotated, not just relied on being "probably fine."

## Transport

HTTPS/TLS everywhere, no plaintext HTTP endpoint in any environment past local dev.

## Rate limiting

**BUILT 2026-12-01** (`app/core/rate_limit.py`, Redis fixed windows, no extra library). Login: 10 tries per address+email and 100 per address in 15 minutes, 50 per account per hour. Refresh: 300 per address per 15 minutes. Emails (forgot password, resend verification): 5 per account and 30 per address per hour, counted for unknown addresses too. Token and password forms (register 30, verify-email 60, reset-password 60, invite-preview 60, accept-invite 60, accept-invite-existing 30, change-password 20, delete-organization 20) per address per 15 minutes. Refusal: **429** `RATE_LIMITED` with `Retry-After`. The caller's address is the last `X-Forwarded-For` entry (set by Caddy; the api has no public port). **Accepted trade-offs:** if Redis is unreachable requests are allowed (logged); someone could hold one account at its hourly limit from many addresses. Switch: `RATE_LIMIT_ENABLED`. Original note: login and refresh endpoints get basic rate limiting per IP/account (e.g. via `slowapi` or a reverse-proxy layer) to blunt credential-stuffing and brute-force attempts. Not built yet, flagged as an MVP-baseline item, not a Phase 2 nice-to-have, an unthrottled login endpoint is a real, immediate risk, not a hypothetical one.

## Data protection — flagged as needing legal review, not asserted as compliant

This product stores real personal data (employee names, contact info, employment details) for a Nigerian company. Nigeria's Data Protection Act (NDPA, 2023) governs this, but specifics of what it requires (data subject rights, breach notification timelines, cross-border transfer rules if hosting moves to Azure regions outside Nigeria) haven't been verified against current legal guidance. Same posture as the payroll statutory rates in `01_REQUIREMENTS.md` §9: don't treat anything here as settled without a professional (legal, in this case) sign-off before real customer data is stored.

## Audit Log (added to MVP scope 2026-09-06)

A dedicated `Audit Log` module, infrastructure category, same shape as Notifications: every domain module calls into it whenever it performs a mutating action, it calls out to nothing. See `02_SYSTEM_DESIGN.md` and `04_DATABASE.md` Cluster 9. Reasoning: unlike a deferrable feature, uninstrumented write paths can't be fixed retroactively, history not captured now is gone. The capture mechanism is MVP; a dedicated viewer screen for browsing that history is not required at the same time, the data isn't lost by building the screen later.

## Explicitly not built for MVP

- **Instant credential revocation** — see `03_ARCHITECTURE.md`, bounded by the access token's short expiry instead.
- **Audit log viewer screen** — the capture mechanism above is MVP; a UI for browsing recorded history can follow later without losing anything.
