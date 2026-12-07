# QA Dashboard inside Eaglelion: design and plan

|                |                                                                                                                                                               |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Status         | Build plan, waiting for the owner's go-ahead (nothing built yet)                                                                                              |
| UI mockups     | https://claude.ai/artifact/AuFnjEfFG9Q1vhUxT52kEY (14 screens, sample data)                                                                                   |
| Date           | 2 December 2026                                                                                                                                               |
| Source product | ELST QA Dashboard (Next.js + Prisma on Vercel/Neon), Phase 1 as built, 111 of 114 requirements Done                                                           |
| Target         | Eaglelion (this repo: Plane CE 1.4.2 fork, Django + Celery + React Router)                                                                                    |
| Out of scope   | **Everything Redmine** (Redmine tab, Redmine status on defects, Redmine section in reports, `redmine.view`, the Redmine retirement switch). Dropped entirely. |

---

## 1. What we are integrating

The QA Dashboard does five jobs. Each one gets a home in Eaglelion:

| #   | QA Dashboard job                     | What it is today                                                                                                                                                                               | Where it goes in Eaglelion                                                                                                                                                                                      |
| --- | ------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | **Test progress from Google Sheets** | Suites (one ELST-template workbook each), read-only Google consent per Admin, sync engine, metrics per module, blocked reasons, snapshots, data-quality warnings, QA allocation, sync history  | **New**: a `qa` backend module + a **QA** area in each project                                                                                                                                                  |
| 2   | **Defects**                          | Every Failed row in the sheets, with the assigned-QA rule for who may raise the bug                                                                                                            | **New**: QA → Defects page                                                                                                                                                                                      |
| 3   | **Bug Tracker**                      | Jira-style tracker: 20 statuses, board, list, sprints, comments, @mentions, watchers, links, attachments, notifications, My work, report, saved views, ageing alerts, similar-bug hints        | **Mostly existing**: bugs become **Eaglelion work items** with a QA detail block. Eaglelion already has the board, list, cycles, comments, mentions, subscribers, relations, attachments, notifications, views. |
| 4   | **PRD analysis and traceability**    | PDF upload, built-in rule-based analyser, modules/requirements/acceptance criteria/edge cases/BA questions, requirement ↔ test-case trace (exact, confirmed, auto-matched), version comparison | **New**: QA → PRD page (port of `lib/prd`)                                                                                                                                                                      |
| 5   | **Insights, reports and QA KPIs**    | Release readiness, trends, frozen project reports (PDF + Word, AI-drafted text), 15 QA KPIs with leaderboard                                                                                   | **New**: QA → Insights, Reports, QA KPIs, **plus** wiring QA bugs into Eaglelion's existing KPI framework (section 6.6)                                                                                         |

The integration is worth it mainly because of the overlap. About half of the QA Dashboard's code (sign-in, roles,
users, projects, the bug tracker's generic parts, notifications, activity log, trash, sprints, saved views) **already
exists in Eaglelion** and is deleted, not ported. What is ported is the QA-specific part: sheets, sync, metrics,
defects, the QA rules on bugs, PRD analysis, reports and QA KPIs.

---

## 2. Requirements analysis (what must survive the move)

Requirement IDs are from the QA Dashboard's `PRD.md`. "Keep" means behaviour must be identical after the move.

### 2.1 Kept as-is (ported)

| Area             | IDs                           | The rules that matter                                                                                                                                                                                                                                                                                                                                             |
| ---------------- | ----------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Suites           | SUITE-1..14                   | One suite = one Google Sheet in the ELST template; paste a link, preview, short name, enable/disable, reconnect; template "Make a copy" link; sheet script version check (v2.7, CR-036)                                                                                                                                                                           |
| Google access    | T-1, SEC                      | **Read-only**, with the connecting Admin's own consent (not a service account); scopes `spreadsheets.readonly` + `drive.metadata.readonly`; refresh token encrypted; **never write to a sheet**                                                                                                                                                                   |
| Sync             | SYNC-1..12, KPI-7/8           | One job per suite, a failing suite never stops the others; skip when Drive modified time is unchanged; read Overall_Tracker, Blocked_Tracker, QA_Tracker, then module tabs in batches; one transaction per suite; 401/403 → "Needs reconnect"/"No access"; backoff on 429/5xx; one job at a time per Google account; scheduled Sync All on working days 16:00 UTC |
| Parser           | PRD Appendix A                | Bounded ranges; header row found by "Title"; status vocabulary (A.4) and severity mapping (A.5); ignored tabs; section/total rows skipped; data-quality warnings never change the sheet's numbers                                                                                                                                                                 |
| Metrics          | PRD 1.5                       | Executed = Passed + Passed/Remark + Failed + Deferred + N/A; Blocked = T+C+F+N; Remaining = Total − Executed − Blocked; Exec % and Pass rate with zero guards. **Dashboards show the sheet's own tracker numbers**; own computations only produce warnings                                                                                                        |
| Dashboards       | PRJ, OVR, QA-1..6             | Portfolio cards, project totals, progress by suite, test matrix, blocked by reason, QA allocation (shared-sheet rule QA-6), "Needs attention"                                                                                                                                                                                                                     |
| Defects          | DEF-1..9                      | Failed cases list with filters/CSV, Inspect, "Open in sheet" deep link, warning when bug closed but sheet still Failed                                                                                                                                                                                                                                            |
| Assigned-QA rule | BUG-30, CR-016                | Only the QA named in the sheet (matched by name or "Name in test sheets", trimmed, case-insensitive, comma-split) may create the bug; unmatched → only roles with "create for any case"                                                                                                                                                                           |
| Bug QA rules     | BUG-8, 15, 21, 28, 29, 32, 33 | Move rules (developers move within work statuses; only **verify** closes/re-opens), re-open counter, QA owner = creator, required fields, sync suggestions (close / re-open), similar-bug hint, ageing alerts (Critical > 3 days, waiting retest > 2 days)                                                                                                        |
| PRD              | SPEC-1..10, CR-021 A–D        | Several PRDs per project, versions, encrypted storage, rule-based analyser (no outside service), review/edit, trace with exact/confirmed/auto/suggested links, PRD ↔ suites, version comparison, coverage in reports                                                                                                                                              |
| Reports          | RPT-1..9, CR-019              | Frozen snapshot, Summary vs Detailed, scorecard + verdict, drafted text (rules; LLM optional, only facts sent), paginated preview, PDF + Word, finalize/revise versions                                                                                                                                                                                           |
| Insights         | CR-025, CR-026                | Release readiness (live scorecard) and weekly trends, computed on request, nothing stored                                                                                                                                                                                                                                                                         |
| QA KPIs          | KPI-1..9, CR-038              | 15 KPIs, 0–100 scores, weighted overall, leaderboard rules (QA sees only own score + rank + team average), private encrypted notes, settings, fairness rules                                                                                                                                                                                                      |
| Security         | SEC-1..8                      | Sensitive sheet text and bug text encrypted at rest (AES-256-GCM); every endpoint checks role + project access                                                                                                                                                                                                                                                    |

### 2.2 Replaced by what Eaglelion already has

| QA Dashboard feature                                                                          | Eaglelion replacement                                                                          | Gap to close                                                                                           |
| --------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| Auth.js Google sign-in, username accounts, access requests, awaiting-access page (AUTH-1..11) | Eaglelion sign-in (password, magic code, Google/GitHub/GitLab OAuth), 2FA, admin user creation | None. People sign in to Eaglelion. Add **"Name in test sheets"** to the profile                        |
| 7 roles + custom roles + RolePolicy (RBAC-1..9)                                               | Workspace roles (Admin/Member/Guest bases) + custom roles + **feature permission registry**    | Register `qa.*` permissions (section 5); create QA, Developer, PM, Dev Operation roles as custom roles |
| Projects, members, project keys                                                               | Eaglelion projects, members, identifier                                                        | Turn QA on per project with a feature switch, like Releases                                            |
| Bug list, board, filters, saved views, CSV                                                    | Work items list/board/spreadsheet, views, filters, export                                      | Add QA fields as filters and columns                                                                   |
| Sprints                                                                                       | **Cycles**                                                                                     | None                                                                                                   |
| Comments, @mentions, watchers, links, history                                                 | Comments, mentions, subscribers, relations (`duplicate`, `blocked_by`, `relates_to`), activity | None                                                                                                   |
| Attachments (browser-side AES)                                                                | Issue attachments on MinIO with signed URLs                                                    | See decision D-6                                                                                       |
| Notification bell                                                                             | Eaglelion notifications (+ email, Telegram)                                                    | QA events (ready for retest, re-open) already come from state changes                                  |
| My work                                                                                       | Eaglelion "your work" / profile pages                                                          | Add three QA lists (section 4.5)                                                                       |
| Activity log (180 days, append-only)                                                          | `workspace_activity_logs` (6 months)                                                           | Log the new QA actions                                                                                 |
| Trash                                                                                         | Soft delete + archives                                                                         | None                                                                                                   |
| Quick search (Ctrl+K)                                                                         | Eaglelion command palette                                                                      | Add PRD requirement results (later)                                                                    |
| System health page                                                                            | Super Admin + existing checks                                                                  | Add QA checks: Google connections, last sync, sheet script versions                                    |
| PWA install                                                                                   | Not needed                                                                                     | Dropped                                                                                                |

### 2.3 Dropped

- **All Redmine features** (as instructed).
- The QA Dashboard's own Vercel/Neon/Inngest/Vercel Blob/Vercel Cron infrastructure: replaced by Eaglelion's
  PostgreSQL, Celery + beat, RabbitMQ, MinIO and Vault.
- Voice messages (BUG-31) are dropped from the first release. They come back later as an attachment recorder in the
  Eaglelion work item (it is browser-only, no server change).

---

## 3. Architecture

### 3.1 Approach: native port, not an iframe

| Option                                                                                                            | Verdict                                                                                                                                                     |
| ----------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A. Keep the Next.js app running beside Eaglelion, single sign-on, embed it in an iframe                           | **No.** Two databases, two permission systems, two design systems, bugs in two places. It looks integrated but is not, and both must be maintained forever. |
| B. **Port the QA domain into Eaglelion** (Django + Celery backend, React pages in `apps/web`), bugs as work items | **Yes.** One sign-in, one permission model, one bug list, and the QA data can feed the KPI framework, the Executive Dashboard and Griffin.                  |

The port is a **translation of the rules, not a redesign**. The TypeScript modules with the real logic are about
16k lines (`lib/sync`, `lib/google`, `lib/metrics`, `lib/defects`, `lib/bugs` rules, `lib/prd`, `lib/reports`,
`lib/kpi`). They move to Python one by one, each with golden tests that prove the Python output equals the
TypeScript output on the same inputs (section 7.2).

### 3.2 Where things live

```mermaid
flowchart TB
  subgraph web["apps/web (React Router + MobX)"]
    QAHOME[Workspace: QA home<br/>portfolio cards, My QA work]
    QAPRJ[Project: QA area<br/>Overview, Defects, Test management,<br/>PRD, Insights, Reports, QA KPIs]
    WI[Work items<br/>+ QA detail block on bugs]
    QASET[Settings: QA<br/>lists, required fields, ageing,<br/>KPI settings, template link]
  end
  subgraph api["apps/api (Django + DRF)"]
    V[plane/app/views/qa/*]
    S[plane/qa/ domain:<br/>sheets, sync, metrics, defects,<br/>bugs rules, prd, reports, kpi]
    P[utils/permissions: qa.* permissions]
    K[utils/kpi_framework:<br/>QA issue-tracker provider]
  end
  subgraph worker[Celery worker + beat]
    T1[qa.sync_suite per suite]
    T2[qa.scheduled_sync_all 16:00 UTC Mon–Fri]
    T3[qa.analyse_prd]
    T4[qa.render_report PDF/Word]
  end
  G[(Google Sheets + Drive<br/>read only)]
  PG[(PostgreSQL)]
  S3[(MinIO)]
  web --> V --> P
  V --> S --> PG
  V -- queue --> T1 & T3 & T4
  T1 --> G
  T1 & T3 & T4 --> PG
  T3 & T4 --> S3
  K --> PG
```

### 3.3 Backend layout (new code)

```
apps/api/plane/
  db/models/qa.py                 all QA models (section 3.4); migrations in db/migrations/
  qa/                             domain logic, no HTTP (ported from the QA Dashboard lib/)
    google/      client.py (Sheets/Drive, backoff), oauth.py (consent flow), crypto (uses db.fields encryption)
    sync/        parser.py, engine.py, script_version.py, history.py
    metrics/     formulas.py, project.py, trends.py
    defects/     service.py, case_owner.py (assigned-QA rule), filters.py
    bugs/        rules.py (move rules, required fields), suggestions.py, similar.py, ageing.py, report.py, my_work.py
    prd/         extract.py, analyse.py, checklist.py, questions.py, match.py, trace.py, compare.py
    reports/     snapshot.py, scorecard.py, draft.py, blocks.py, render.py, docx.py, pdf.py, live_readiness.py
    kpi/         catalogue.py, compute.py, load.py
  app/views/qa/                   DRF views, one file per area
  app/urls/qa.py                  /api/workspaces/<slug>/projects/<id>/qa/...
  bgtasks/qa_*.py                 Celery tasks
  utils/permissions/registry.py   + qa.* permissions
  utils/kpi_framework/providers.py + internal QA provider
```

### 3.4 Data model

New tables, all `ProjectBaseModel` (workspace + project + audit fields + soft delete) unless noted. Prisma names in
brackets.

| Table                                                                              | From                                                  | Notes                                                                                                                                                                                                                          |
| ---------------------------------------------------------------------------------- | ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `qa_project_settings`                                                              | `Project` QA columns                                  | One-to-one with project: `sheet_template_url` override, defaults for category/stage                                                                                                                                            |
| `qa_google_connections`                                                            | `GoogleConnection`                                    | **Workspace** scoped, per user: `refresh_token` as `EncryptedTextField`, scopes, status. Separate from sign-in `accounts` (sign-in asks only email/profile)                                                                    |
| `qa_suites`                                                                        | `Suite`                                               | sheet id, name, column/status mapping, last synced / modified time, lock, warnings, script version, test window (KPI-6), source = `google_sheet` (keeps the Phase 2 `native` door open)                                        |
| `qa_suite_connections`                                                             | `SuiteConnection`                                     | which Google connection reads the suite; CONNECTED / NEEDS_RECONNECT / NO_ACCESS                                                                                                                                               |
| `qa_sync_runs`, `qa_suite_sync_results`                                            | `SyncRun`, `SuiteSyncResult`                          | QUEUED / RUNNING / SUCCEEDED / FAILED / SKIPPED_UNCHANGED, scheduled flag                                                                                                                                                      |
| `qa_module_metrics`, `qa_blocked_metrics`, `qa_qa_metrics`                         | `ModuleMetric`, `BlockedMetric`, QA_Tracker rows      | latest counts                                                                                                                                                                                                                  |
| `qa_metric_snapshots`                                                              | `MetricSnapshot`                                      | totals + modules JSON per sync (trends, reports)                                                                                                                                                                               |
| `qa_test_cases`                                                                    | `TestCase`                                            | every case row: module, tc number, title, result, requirement IDs, assigned QA, detail completeness, steps, blocked reason, first seen/executed/failed/blocked dates                                                           |
| `qa_defects`                                                                       | `Defect`                                              | failed cases; remark/expected/steps **encrypted**; link to the bug work item (no Redmine fields)                                                                                                                               |
| `qa_assignment_changes`                                                            | `QaAssignmentChange`                                  |                                                                                                                                                                                                                                |
| `qa_bug_details`                                                                   | `Bug` QA fields                                       | **One-to-one with `issues`**: tracker (Bug/Vulnerability/Improvement/Task), severity, category, testing stage, found in build, fixed in build, steps / expected / actual (**encrypted**), QA owner, reopen count, blocked flag |
| `qa_bug_cases`                                                                     | `BugCase`                                             | issue ↔ (suite, module, tc); unique per case (one bug per case)                                                                                                                                                                |
| `qa_bug_categories`, `qa_testing_stages`, `qa_trackers`                            | `BugCategory`, `TestingStage`, setting `bug.trackers` | workspace lists, sort order, archived                                                                                                                                                                                          |
| `qa_settings`                                                                      | `AppSetting` keys                                     | workspace scoped: required fields, ageing limits, statuses shown, attachment limit, KPI settings                                                                                                                               |
| `qa_prds`, `qa_prd_suites`, `qa_prd_documents`, `qa_prd_modules`, `qa_trace_links` | `Prd*`, `TraceLink`                                   | encrypted names/outline/analysis; files in MinIO                                                                                                                                                                               |
| `qa_reports`                                                                       | `Report`                                              | number + version, format, period, status, frozen snapshot JSON, sections JSON, pdf/docx paths in MinIO                                                                                                                         |
| `qa_kpi_notes`                                                                     | `KpiNote`                                             | encrypted                                                                                                                                                                                                                      |

Not ported: `User`, `Account`, `Session`, `RolePolicy`, `CustomRole`, `ProjectMember`, `ActivityLog`, `Sprint`,
`BugComment`, `BugEvent`, `BugWatcher`, `BugLink`, `BugAttachment`, `BugNotification`, `SavedView` (Eaglelion's
own tables cover them).

---

## 4. What it looks like in Eaglelion

### 4.1 Turning QA on for a project

**Project settings → Features → QA testing** (a switch, like Releases: new `Project.qa_view` boolean). When it is
on:

- the project gets a **QA** item in the sidebar
- the project's states get the QA statuses that are missing (section 4.4)
- work items in the project can be marked as a **QA bug** (the QA detail block appears)

### 4.2 Navigation

```
Workspace sidebar                     Project sidebar (QA on)
─────────────────                     ───────────────────────
  Home                                  ▸ CBE SuperApp
  Your work                               Work items
  Dashboard                               Cycles
  Analytics                               Modules
  KPI                                     Pages
  Approvals                               Releases
▶ QA            ← new, portfolio          QA            ← new
  Projects                                  Overview
                                            Defects
                                            Test management
                                            PRD & traceability
                                            Insights
                                            Reports
                                            QA KPIs
```

Each QA sub-page shows only for people who hold its permission (section 5). Bugs are not a separate QA page: they
are the project's **Work items**, with a ready-made **"Bugs"** view (QA bugs only, QA columns shown).

### 4.3 Screens

**Workspace → QA (portfolio)**: the QA Dashboard's Projects home.

```
┌ QA ─────────────────────────────────────────────────────────── [Sync all] ┐
│ ● All projects   12,480 cases   9,931 executed   9,402 passed   212 failed │
│ ████████████████████████████████████░░░░░░░  79.6% executed               │
├────────────────────────────────────────────────────────────────────────────┤
│ My QA work:  Assigned to me 4 · Waiting for my retest 2 · Reported by me 9 │
├────────────────────────────────────────────────────────────────────────────┤
│ [search]  (All) (Needs attention) (Disabled)                     Sort ▾    │
│ ┌ CBE SuperApp ──────┐ ┌ Telebirr USSD ─────┐ ┌ Awash Retail ───────┐     │
│ │ 84% exec · 31 fail │ │ 62% · 4 fail · ⚠   │ │ 97% · 0 fail        │     │
│ │ ███████████░░░     │ │ ████████░░░░░░     │ │ █████████████░      │     │
│ │ QA: Hana, Abel     │ │ Needs attention    │ │ synced 2 h ago      │     │
│ └────────────────────┘ └────────────────────┘ └─────────────────────┘     │
└────────────────────────────────────────────────────────────────────────────┘
```

**Project → QA → Overview**: totals card, progress by suite, the test matrix (suite × module: passed, failed,
blocked, N/A, deferred, remaining), blocked by reason (T/C/F/N), data-quality warnings.

**Project → QA → Defects**: failed cases table.

```
Module        TC     Title                         Sev     Assigned QA  Bug        Status
Onboarding    TC-14  OTP not resent after 60s      Major   Hana         CBE-212 ↗  Ready for Test
Transfers     TC-03  Fee shown twice on confirm    Minor   Abel         [Create]
Wallet        TC-41  Balance stale after top-up    Critical Unmatched   Not matched: ask a QA lead
```

**Create** opens Eaglelion's normal _Create work item_ modal, pre-filled from the case (title, description,
steps, expected, actual from the remark), with the QA detail block filled and the case linked. Same assigned-QA
rule as today.

**Project → QA → Test management**: suites (add with Google consent, preview, mapping, script version badge,
enable/disable, reconnect), QA allocation, sync history with live progress.

**Work item page (a QA bug)**: the normal Eaglelion work item, plus a **QA** card in the sidebar:

```
┌ QA ─────────────────────────────┐
│ Tracker      Bug                │
│ Severity     ● Major            │
│ Category     Mobile             │
│ Stage        UAT                │
│ Found in     1.8.0 (412)        │
│ Fixed in     —                  │
│ QA owner     Hana T.            │
│ Re-opened    1×                 │
│ Failed case  Onboarding / TC-14 │  ↗ open in sheet
├─────────────────────────────────┤
│ Steps · Expected · Actual  ▾    │  (encrypted fields)
└─────────────────────────────────┘
 ⚠ The sheet no longer shows this case as Failed. Close this bug?  [Close] [Dismiss]
 ⏱ Overdue: waiting for retest for 3 days
```

**PRD & traceability, Insights, Reports, QA KPIs**: same screens as today, rebuilt with `@plane/ui`/`propel`
components and Eaglelion's look. The EagleLion `DESIGN.md` rules (result colours keep their meaning; no new colour
per screen) carry over.

**Workspace settings → QA**: categories, testing stages, trackers, statuses shown, required bug fields, ageing
limits, attachment limit, QA KPI settings, sheet template link, Google connections (yours).

### 4.4 Bug statuses → project states

States in Eaglelion belong to the project and are shared by every work item in it, so the QA statuses are
**merged into the project's states** when QA is turned on. Matching ones are reused; missing ones are added. Each QA
status gets a `system_key` (Eaglelion already uses `system_key` for its On Hold and Parked states), so the QA rules
never depend on a state's display name.

| QA group       | QA status                                                                    | Eaglelion state (group)             | system_key                                         |
| -------------- | ---------------------------------------------------------------------------- | ----------------------------------- | -------------------------------------------------- |
| To Do          | Open                                                                         | Todo (unstarted), reused            | `qa_open`                                          |
|                | Re-Opened                                                                    | **Re-Opened** (unstarted), added    | `qa_reopened`                                      |
|                | Failed (hidden)                                                              | added only if shown                 | `qa_failed`                                        |
| In Progress    | InProgress                                                                   | In Progress (started), reused       | `qa_in_progress`                                   |
|                | Code Review, Fixed                                                           | **added** (started)                 | `qa_code_review`, `qa_fixed`                       |
|                | Blocked Test (hidden)                                                        | added only if shown                 | `qa_blocked_test`                                  |
| Waiting for QA | Ready for Test                                                               | **Ready for Test** (started), added | `qa_ready_for_test`                                |
| Done           | Closed                                                                       | Done (completed), reused            | `qa_closed`                                        |
|                | Passed, New Requirement, 3rd Party, Core Banking, CPS Config, Manage from DB | added only if shown (completed)     | `qa_*`                                             |
|                | Duplicate, Invalid, Cannot Recreate                                          | added (**cancelled**)               | `qa_duplicate`, `qa_invalid`, `qa_cannot_recreate` |
| Deferred       | Parked                                                                       | Parked (on_hold), reused            | `qa_parked` (alias of `parked`)                    |
|                | TBI on Pilot                                                                 | added only if shown (on_hold)       | `qa_tbi_on_pilot`                                  |

Putting Duplicate, Invalid and Cannot Recreate into the **cancelled** group keeps them out of "completed"
throughput in Eaglelion's analytics and KPIs, which is what the QA KPI "valid bug rate" means anyway.

**Move rules (BUG-8)** run in the work item update path **only for QA bugs** (items with a `qa_bug_details` row):

- within To Do / In Progress / Waiting for QA: the project's normal edit rights, or `qa.bug.move_own` on your own bug
- into or out of Done, Cancelled or Deferred, into Re-Opened, or back from Ready for Test to To Do: needs
  `qa.bug.verify`
- each move into Re-Opened increments `reopen_count`

Plain work items (tasks, stories) are not touched by these rules.

### 4.5 My work

Eaglelion's **Your work** page gets a **QA** tab with the three QA lists: _Assigned to me_ (open bugs I develop),
_Waiting for my retest_ (Ready for Test and I am the QA owner), _Reported by me_ (open). The QA portfolio shows the
same three counts (screen above).

---

## 5. Roles and permissions

QA permissions go into Eaglelion's feature permission registry (`utils/permissions/registry.py`), in a new group
**"QA testing"**. Project scope comes from Eaglelion's project membership (the QA Dashboard's `ASSIGNED` scope) or
the existing `projects.view_all` permission (its `ALL` scope).

| Eaglelion permission                                            | Replaces (QA Dashboard)                                | Default holders                                              |
| --------------------------------------------------------------- | ------------------------------------------------------ | ------------------------------------------------------------ |
| `qa.view_dashboards`                                            | `page.overview`, `page.test_management` (read)         | Admin, QA, PM, Developer, Dev Operation, Guest (allow_guest) |
| `qa.view_defects`                                               | `page.defects`                                         | same as above                                                |
| `qa.manage_suites`                                              | `suites.manage`                                        | Admin, QA Lead                                               |
| `qa.run_sync`                                                   | `sync.run`                                             | Admin, QA Lead, QA                                           |
| `qa.export`                                                     | `defects.export`, `bug.export`                         | Admin, QA, PM, Dev Operation                                 |
| `qa.bug.create_any_case`                                        | `bug.create_any_case`                                  | Admin, QA Lead                                               |
| `qa.bug.verify`                                                 | `bug.verify`                                           | Admin, QA Lead, QA                                           |
| `qa.bug.move_own`                                               | `bug.move_own`                                         | Developer                                                    |
| `qa.bug.change_qa_owner`                                        | `bug.qa_owner`                                         | Admin, QA Lead                                               |
| `qa.bug.report`                                                 | `bug.report`                                           | Admin, PM, Dev Operation                                     |
| `qa.prd.view` / `qa.prd.manage`                                 | `prd.view` / `prd.manage`                              | view: Admin, PM, QA, Developer · manage: Admin, QA Lead      |
| `qa.report.view` / `qa.report.create`                           | `report.view` / `report.create`                        | view: Admin, PM · create: Admin, QA Lead                     |
| `qa.insights.view`                                              | readiness and trends                                   | Admin, QA Lead                                               |
| `qa.kpi.view_leaderboard` / `qa.kpi.view_own` / `qa.kpi.manage` | KPI-4                                                  | Admin / QA / Admin                                           |
| `qa.settings.manage`                                            | `lists.manage`, `statuses.manage`, `attachments.limit` | Admin                                                        |

Generic bug rights (create, edit, assign, comment, delete) are **Eaglelion's own project rights** on work items. The
QA Dashboard's roles become custom workspace roles:

| QA Dashboard role | Eaglelion                                                               |
| ----------------- | ----------------------------------------------------------------------- |
| Super Admin       | Workspace Admin (+ instance admin for the few)                          |
| Admin             | custom role **QA Lead** (base Admin or Member + project admin, see D-3) |
| QA                | custom role **QA** (base Member)                                        |
| Developer         | existing **Member** + `qa.bug.move_own`                                 |
| PM                | custom role **PM** (base Member)                                        |
| Dev Operation     | custom role **Dev Operation** (base Member)                             |
| Guest             | Guest (never writes, never sees bugs, as today)                         |

---

## 6. How the main flows work after the move

### 6.1 Connecting a sheet

1. QA Lead → Test management → **Connect Google** (once): Eaglelion's Google OAuth client, incremental consent for
   `spreadsheets.readonly` and `drive.metadata.readonly`, `access_type=offline`. The refresh token is stored with
   `EncryptedTextField` in `qa_google_connections`, never sent to the browser.
2. **Add suite**: paste the link → preview (tracker tabs found, modules, script version) → short name → save.

The Google client id and secret are already in Vault for sign-in. The consent screen needs the two extra read-only
scopes added (a Google Cloud console change; see D-5).

### 6.2 Sync

```mermaid
sequenceDiagram
  participant U as QA Lead / beat
  participant A as API /qa/sync
  participant Q as RabbitMQ
  participant W as Celery qa.sync_suite
  participant G as Google
  participant D as PostgreSQL
  U->>A: Sync (project, all, or one suite)
  A->>D: qa_sync_runs row
  A-->>U: run id (page polls /qa/sync/<run>)
  A->>Q: one task per suite
  Q->>W: task (retries 3, Redis lock per Google account)
  W->>G: Drive modified time, trackers, module tabs (batched, read only)
  W->>W: parse, data-quality checks
  W->>D: one transaction: metrics, test cases, defects, snapshot, QA changes
  W->>D: suite result; bug suggestions (close / re-open)
```

Same rules as today, on Eaglelion's infrastructure: Celery replaces Inngest; a Redis lock replaces Inngest's
"one per account" concurrency; beat runs `qa.scheduled_sync_all` at 16:00 UTC Monday to Friday (19:00 Addis Ababa).
Dashboards read only from the database, never from Google.

### 6.3 Failed case → bug → closed

1. Sync saves each Failed case in `qa_defects`.
2. Defects page → **Create** (assigned-QA rule) → work item in the project + `qa_bug_details` + `qa_bug_cases`;
   QA owner = creator; required QA fields checked on the server.
3. Developer moves it through In Progress / Code Review / Fixed → Ready for Test (the QA owner is notified by
   Eaglelion's normal state-change notification).
4. QA verifies: Done (Closed) or Re-Opened (counter +1).
5. Next sync: if the sheet no longer says Failed, the bug shows "Close this bug?"; if it fails again after closing,
   "Re-open this bug?". A person confirms. Nothing changes by itself.

### 6.4 PRD analysis

Upload (PDF ≤ 20 MB, 500 pages) → MinIO → Celery `qa.analyse_prd` → Python port of the analyser. The library
choice matters because the analyser needs each text piece's position, size and boldness: **pdfplumber**
(pdfminer.six, MIT) gives that. Still rules only, and nothing leaves the server.

### 6.5 Reports

Snapshot, scorecard, blocks and draft are ported as they are. Output:

- **Word**: `python-docx` (replaces the `docx` npm library).
- **PDF**: the HTML from `render.py` printed by headless Chromium in the worker (Playwright for Python). Paged.js
  keeps the page layout identical to today's reports.
- **AI drafting**: uses Eaglelion's instance AI settings (the provider Griffin uses), falls back to the rules, sends
  only `facts_for()`, never bug text, as today.

### 6.6 QA feeds Eaglelion's KPI framework (bonus)

Eaglelion's Development Team KPI scores **Testing & QA Effectiveness (15% of every engineer's score)** from an
external _Issue Tracker API_ that was never connected. Today it runs on `mocks/issueTracker.json`
(`utils/kpi_framework/QA_ISSUE_TRACKER_KPI_INTEGRATION.md`). Once QA bugs are work items with a severity and a
developer, an **internal provider** replaces that call:

- `IssueTrackerProvider` gets an internal mode: bugs from `qa_bug_details` where the assignee is the engineer,
  created in the month, excluding Invalid / Duplicate / Cannot Recreate, with severity mapped to the framework's
  severities.
- The source label on scorecards changes from "mock" to "live". No external URL or token is needed.

The attribution rules (which bugs count as "escaped", for example only stages after QA) need the owner's decision
(D-8).

---

## 7. Delivery plan

### 7.1 Phases

Each phase ends with something people can use and with tests passing. Sizes: S (days), M (1–2 weeks), L (3+ weeks)
for one developer with an agent.

| Phase                                | What ships                                                                                                                                                      | Main work                                                                                                                                                                                                                                                     | Size |
| ------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---- |
| **0. Foundations**                   | QA switch per project, permissions, roles, empty QA area                                                                                                        | `Project.qa_view` + migration; `qa.*` permissions; QA roles seed; `db/models/qa.py` skeleton; routes and sidebar entry (mirror Releases: `features-list.tsx`, `project-navigation.tsx`, `use-navigation-items.ts`, `routes/core.ts`); `packages/types` for QA | M    |
| **1. Sheets and dashboards**         | Connect Google, suites, sync, Overview, Test management, QA portfolio, sync history                                                                             | Port `lib/google`, `lib/sync` (parser + engine), `lib/metrics`; Celery tasks + beat; golden tests against the TS parser; UI for portfolio, overview, matrix, allocation, suites                                                                               | L    |
| **2. Defects and bugs**              | Defects page, create bug from case, QA detail on work items, QA states and move rules, suggestions, similar bugs, ageing, My work QA tab, Bugs view, bug report | `qa_bug_details` + issue serializer/filters; state merge on QA switch; move rules hook in issue update; port `case-owner`, `similar`, `ageing`, `my-work`, `report`                                                                                           | L    |
| **3. Insights and QA KPIs**          | Release readiness, trends, QA KPIs leaderboard and settings; KPI framework internal provider                                                                    | Port `lib/kpi`, `live-readiness`, `trends`; provider change in `kpi_framework`                                                                                                                                                                                | M    |
| **4. PRD and traceability**          | PRD upload/analysis/review, traceability matrix, version compare, PRD ↔ suites                                                                                  | Port `lib/prd` (largest single module) with pdfplumber; golden tests on the same PDFs                                                                                                                                                                         | L    |
| **5. Reports**                       | Generate, edit, preview, finalize, PDF and Word                                                                                                                 | Port `lib/reports`; Chromium in the worker image; python-docx                                                                                                                                                                                                 | L    |
| **6. Move the data and switch over** | Everyone works in Eaglelion; old app read-only, then retired                                                                                                    | `manage.py import_qa_dashboard` (section 7.3); redirects from old bug keys; checklist sign-off                                                                                                                                                                | M    |

Phases 1 and 2 are the minimum that lets the QA team move. Phases 3 to 5 can follow while the old app stays
available read-only for those screens.

### 7.2 How we prove nothing changed (parity)

- **Golden tests**: run the QA Dashboard's TypeScript parser, metrics, case-owner, similar-bug, PRD analyser, match
  and KPI functions on fixed inputs (real anonymised workbooks and PDFs), save the output as JSON fixtures, and
  require the Python ports to produce the same JSON. This catches most porting mistakes.
- **Port the existing tests**: the QA Dashboard has 576 Vitest tests. The rule tests move to `apps/api/plane/tests/unit/qa/`; the
  permission test that fails when a route skips the guard becomes a contract test over every `qa` URL.
- **Side-by-side run** before switch-over: both apps sync the same suites for a week and a script compares totals per
  suite and module.

### 7.3 Data migration (Phase 6)

A management command `import_qa_dashboard --source <read-only Postgres URL> [--dry-run]`:

| Data                                                          | How                                                                                                                                                                                                                                      |
| ------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| People                                                        | matched by email to Eaglelion users; unmatched listed for the admin (username-only accounts need an Eaglelion account first)                                                                                                             |
| Projects                                                      | mapped by a small mapping file (QA project → Eaglelion project); QA switched on                                                                                                                                                          |
| Suites, metrics, snapshots, test cases, defects, sync history | copied; encrypted text decrypted with the QA Dashboard key and re-encrypted with Eaglelion's                                                                                                                                             |
| Google connections                                            | **not copied**: each QA Lead reconnects once (safer than moving refresh tokens between systems)                                                                                                                                          |
| Bugs                                                          | → work items + `qa_bug_details`; status → state by `system_key`; old key kept in `external_source="qa-dashboard"`, `external_id="CBE-012"`; comments, history (as activity), watchers (subscribers), links (relations), sprints (cycles) |
| Attachments, PRD files, report files                          | decrypted with the QA Dashboard key, uploaded to MinIO                                                                                                                                                                                   |
| PRDs, trace decisions, reports, KPI notes, lists, settings    | copied                                                                                                                                                                                                                                   |
| Activity log                                                  | not copied (kept in the old database until its 180 days run out)                                                                                                                                                                         |
| Redmine data                                                  | not copied                                                                                                                                                                                                                               |

Switch-over: freeze the old app (read-only), final import, compare counts, open Eaglelion to the team, redirect old
URLs (`/project/<id>/bugs/CBE-012` → the work item found by `external_id`).

---

## 8. Decisions needed from the owner

| #    | Question                                                                                                                                           | Recommendation                                                                                                                                                          |
| ---- | -------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| D-1  | Bugs as **Eaglelion work items** (one list, one board), or a separate QA bug list?                                                                 | Work items. Otherwise we keep two trackers.                                                                                                                             |
| D-2  | Bug keys: QA used `CBE-012`, Eaglelion uses `CBE-12` from the project identifier. Keep old keys searchable only?                                   | Yes: new bugs get Eaglelion numbers; old keys stay findable and redirect.                                                                                               |
| D-3  | Should "QA Lead" (the QA Dashboard's Admin) be a workspace Admin, or a Member who is project admin on their projects?                              | Member + project admin: the QA Dashboard's Admin only ran _their_ projects.                                                                                             |
| D-4  | QA statuses merged into the project's states (section 4.4), or a separate QA-only project per product?                                             | Merge, with `system_key`s, adding only the statuses that are shown.                                                                                                     |
| D-5  | Google: reuse Eaglelion's OAuth client with two extra read-only scopes, or a separate Google app for Sheets?                                       | Reuse, with incremental consent (only QA Leads are asked).                                                                                                              |
| D-6  | Attachments: the QA Dashboard encrypts files in the browser; Eaglelion stores them in MinIO with signed URLs. Keep browser encryption for QA bugs? | Use Eaglelion's attachments, and turn on MinIO server-side encryption for the bucket. Browser encryption on one kind of work item only would split the attachment code. |
| D-7  | Bug text: the QA Dashboard encrypts description and comments; Eaglelion's work item description and comments are not encrypted.                    | Encrypt the QA fields (steps, expected, actual, sheet text). Leave description and comments as Eaglelion stores them, unless security requires all of it.               |
| D-8  | KPI framework: which QA bugs count as an engineer's "escaped" bugs (all valid bugs, or only those found at UAT/Staging/Production)?                | Only stages after QA, excluding Invalid / Duplicate / Cannot Recreate.                                                                                                  |
| D-9  | Which workspace(s) get QA? The QA Dashboard is one company-wide space; Eaglelion has several workspaces.                                           | One workspace first (the one holding the client projects); the design works per workspace.                                                                              |
| D-10 | Release order: ship Phases 1+2 and move the team, or wait for all phases?                                                                          | Ship 1+2 first; the old app stays read-only for PRD, Reports and KPIs until Phases 3 to 5 land.                                                                         |

---

## 9. Risks

| Risk                                                     | Effect                                     | Mitigation                                                                                            |
| -------------------------------------------------------- | ------------------------------------------ | ----------------------------------------------------------------------------------------------------- |
| Port changes a rule silently (parser, metrics, matching) | Wrong numbers on dashboards and reports    | Golden tests (7.2) + a week of side-by-side sync                                                      |
| Changing the shared work item update path                | Breaks non-QA work items or the KPI engine | Rules run only for items with `qa_bug_details`; contract tests for plain items; KPI tests rerun       |
| Extra project states confuse non-QA work                 | Cluttered state pickers                    | Add only shown statuses; group them; QA states hidden from non-bug items in the picker (later polish) |
| Chromium in the worker image                             | Bigger image, memory on report runs        | Separate `qa-reports` Celery queue/worker if needed                                                   |
| Google consent screen change                             | QA Leads can't connect until approved      | Do it in Phase 0                                                                                      |
| Sheet script keeps evolving (v2.7 →)                     | Parser falls behind                        | Script version check stays; `docs/sheet-template/` moves into this repo                               |
| Two systems during the move                              | Bugs logged in the wrong place             | Freeze the old app's Create bug at switch-over                                                        |

---

## 10. Rules that carry over

These are the QA Dashboard's hard rules. They stay true inside Eaglelion:

1. **Never write to Google Sheets.** Read-only scopes and bounded ranges only.
2. **Dashboards show the sheet's numbers**; own computations only raise data-quality warnings.
3. **Dashboards never call Google live**; they read stored data.
4. **Every QA endpoint checks permission and project access** (one contract test covers all `qa` URLs).
5. **Sensitive sheet text, QA bug fields, PRD content and KPI notes are encrypted at rest**; tokens never reach the
   browser or the logs.
6. **No QA data leaves the server** except opt-in AI drafting of report text, which sends figures only.
