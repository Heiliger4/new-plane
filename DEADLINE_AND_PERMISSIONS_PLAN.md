# Work item permissions grid + missed-deadline approvals: plan

> **Built 2026-11-27** on `feat/deadline-approvals-and-permissions` (5 commits, not pushed). Where the build differs
> from this plan, and why:
>
> - The public API's _edit_ check was **not** added: bots and integrations use it, and a check there could break
>   them on day one (rule 1). Deleting through the app still follows the grid. Worth a separate, announced change.
> - The grid is stored as a nullable field: a teamspace never saved with the grid reads its old level, so no data
>   migration was needed (safer than copying).
> - A developer who leaves isn't replaced by the new assignee (they didn't miss the deadline): their step is recorded
>   as skipped and the case goes to the approvers.
> - Escalation never approves on anyone's behalf: it tells the next level up, who may then decide the late step.
> - Deadline approvals and missed-deadline notifications live in Settings, Notifications (no new settings page).
> - Local test workspace `deadline-qa` (5 test accounts; logins in the gitignored `docs/scripts/LOCAL-ACCESS.md`).

> **Changed later the same day, on KP's requests (this is what is built; it wins over the plan below):**
>
> - **Deadline approvals are always on.** There is no switch. Each workspace counts deadlines from the moment
>   migration 0178 runs (or from when it is first used), so the items that were already overdue on deploy day don't
>   all open cases and notify everyone at once.
> - **No grace period:** a work item is overdue the day after its due date.
> - **The flow:** the developer gives the reason and proposes a new date. The team lead keeps or sets the date and
>   approves. The director keeps or sets the date and approves (final), or sends it to the CTO, who decides. A date set
>   by a higher rank can't be changed by a lower one. A rejected case can be resubmitted. "Send back" was removed (one
>   Reject), and so was the "Due date changes" tab.
> - **Settings** (Settings, Notifications): only "Time per step" (working days each person has before it escalates).
> - **Evening report:** at 18:00 in each workspace's time zone, everyone concerned gets one message listing the work
>   items that missed their deadline that day, in the app, by email and on Telegram. It has its own row in the
>   notification policy ("Daily missed-deadline report"), on in every channel by default.
> - **Also on this branch:** project status (active / on hold; a project on hold is frozen), page exports that keep
>   their images, and the Approvals counts in the sidebar, the tabs and the inbox.
> - **Migrations:** 0172 to 0178.
>
> Written 2026-11-27 as the working plan. The decisions below were made on KP's instruction ("decide like a senior
> engineer"); each one says why.

## 0. Ground rules: this goes to production, so nothing may break

These rules apply to every phase. If one can't be met, stop and tell KP rather than work around it.

1. **Day one behaves exactly like today.** Every teamspace's permissions after the migration are exactly what its
   current level allows (Create and edit / Move only / View only). A test runs each old level through the new checks
   and expects the same answers as the old code, action by action.
2. **Only additions.** New tables, new fields with safe defaults. No column is dropped or renamed in this release:
   the old `can_create_work_items` / `can_move_work_items` stay and are kept in step with the new grid. Older code
   and the public API keep working, and rolling back stays possible.
3. **Every migration can be undone** (`migrate db <previous number>`), and is tested forwards and backwards on the
   local database before it goes anywhere.
4. **The deadline flow counts only from deploy.** _(Was: ships switched off. KP asked for it always on.)_ Only
   deadlines missed after the update goes live open cases, so deploying doesn't flood people with cases for old
   overdue items. The permissions grid has no switch: rule 1 makes it safe by itself.
5. **Edits are never blocked by the deadline flow.** Nobody loses the ability to do something they can do today
   because of Part 2. A due-date change by someone who can't approve deadlines still goes through; it is recorded as
   unapproved, and missed deadlines are measured against the last approved date.
6. **Notifications can't flood people.** The new "deadline" category respects the existing workspace policy and each
   person's settings. Escalations to directors and CTOs go out as one daily summary, not one message per item. The
   daily job is idempotent: running it twice creates nothing twice.
7. **Tests before every commit:** new unit and contract tests for every rule here; type check per app
   (`cd apps/web && npx tsc --noEmit -p .`, never `turbo check:types` while the app runs); `oxlint --deny-warnings`
   on touched files; no `--no-verify`. The **full** backend suite in Docker (about 35 minutes, run in the background)
   passes before the merge request.
8. **Real local testing before the MR** (section 6): the app running, clicked through as each role.
9. **Production care:** KP decides when to push and when to deploy. Before deploying: back up the VPS database
   (`./docs/scripts/setup.sh --export`), then pull and `./docs/scripts/run.sh --restart --prod`. Celery must restart
   too, since it sends the notifications. A rollback plan is written in the MR (section 7).
10. **Small, separate commits** per phase, so any one of them can be reverted without the others.

## 1. Branch

- Branch `feat/deadline-approvals-and-permissions`, cut from `tracker/qa` (c5b162a4, which already contains all of
  `fix/attention-show-all`). Created 2026-11-27, not checked out yet: it gets checked out when KP says start.
- One branch for both parts, one commit or more per phase, one MR into `qa` on the `tracker` remote when KP says.

## 2. Part 1: work item permissions grid (KP's mockup)

**Today:** each global teamspace has a radio button (Create and edit / Move only / View only), stored as two
booleans on `GlobalTeam`. They're checked in `apps/api/plane/utils/permissions/work_items.py` and read in about
17 web files.

**New:** a grid per teamspace, in Edit teamspace in place of the radio group.

| Permission                     | Own work items      | Others' work items  |
| ------------------------------ | ------------------- | ------------------- |
| Create                         | ✓                   | n/a                 |
| View                           | ✓ (always on in v1) | ✓ (always on in v1) |
| Edit                           | ✓                   | ✓                   |
| Move (state, assignees, order) | ✓                   | ✓                   |
| Delete                         | ✓                   | ✓                   |

That's 9 boxes, which matches the mockup's "of 9". The mockup's separate "Edit others" row repeated the Edit ×
others box, so it's dropped. Presets above the grid fill it in one click: **Full** (today's Create and edit),
**Create and edit, no delete** (KP's earlier request), **Move only**, **View only**. The "Select all" and
"Clear all" buttons from the mockup stay; Clear all still leaves View checked.

**Build:**

- **Data:** one `work_item_permissions` JSON field on `GlobalTeam`. The migration fills it from the current level:
  - Create and edit → create, view both, edit both, move both, delete own. Project admins delete any, as today.
  - Move only → view both, move both.
  - View only → view both.

  The two old booleans are written from the grid on every save (rule 2).

- **Server:** checks now take the work item, because own vs. others depends on it:
  - **Edit and move:** the update's fields decide which, using the existing move field list.
  - **Delete:** single delete, bulk delete (each item is checked), and the public API.
  - **Edits through the public API:** today it doesn't check these at all. It gets the same check.
  - **Intake:** accepting an item stays under Move.

  Someone in several teamspaces gets a box if any of them allows it, as today. Not in any teamspace → the default
  teamspace, as today.

- **Web:** a `useWorkItemPermissions(item)` hook replaces the current create/move checks. It hides or disables edit,
  move and delete controls per item, so people don't click something that only gets refused afterwards. The profile
  Teamspaces page shows the grid read-only.

**Decisions:**

- **"Own" = created by me OR assigned to me.** KP's earlier "move assigned tasks" means a developer should handle the
  items they're assigned, not only the ones they typed in.
- **View stays on for both columns in v1** (shown checked and locked). Hiding others' items means filtering every
  list, board, search, dashboard, analytics and notification query. That's high risk, so it's a later phase if
  wanted.
- **Workspace admins** ("administrators" in the mockup) bypass the grid, as today. **Project admins** follow it too,
  keeping their current exceptions: dates, estimate and priority in their projects, setting modules and releases, and
  deleting any item when their grid allows delete.
- **Archiving** follows Edit, not Delete, because an archive can be undone.

## 3. Part 2: missed-deadline justification and approval

**Already exists and gets reused:**

- **Roles:** project CTOs (`Project.ctos`); teamspace leads and directors (`ProjectTeam.leads` / `.directors`); the
  workspace Director role (`utils/directors.py`).
- **Dates and history:** `Issue.target_date` and `completed_at`; the target_date activity history.
- **Overdue and on-hold logic:** in `utils/executive_dashboard.py`, including the `ON_HOLD_KEYS` states.
- **Working-day maths:** `utils/kpi_framework/calendar.py`.
- **Notifications:** in-app, email (Mailjet) and Telegram, plus the notification policy.
- **Scheduled jobs:** Celery beat.

**New tables (only additions):**

1. **Deadline history:** work item, date, previous date, who asked, the reason, the status (approved / pending /
   rejected), who decided, when and their comment. The latest approved row is the **approved deadline**.
2. **Delay case:** one per (work item, developer, missed approved date); a unique constraint makes it idempotent.
   - **Statuses:** awaiting justification → pending team lead → pending director → pending CTO → approved. The case
     can also be returned to the developer, or rejected (final).
   - **Data:** the justification and its category (blocked by another item, scope change, third party,
     underestimated, other), days late, and timestamps.
3. **Decision log** (rows are only ever added): case, step, who acted and in which role, the decision (submitted /
   approved / returned / rejected / skipped / escalated), the comment, a copy of the justification, and the date and
   time.

**Detection:** a daily Celery beat job at 06:00 East Africa Time (03:00 UTC), run only when the workspace setting is
on. It covers open items whose approved deadline is in the past, excluding the on-hold states. Completing an item
after its approved deadline also opens a case if none is open.

**Approval chain:** developer → teamspace lead → director → CTO.

- **The chain:** the leads of the developer's teamspace(s) in that project, then their directors (falling back to
  the workspace's Directors), then the project's CTOs.
- **Who acts:** any one person in a role can act, and the first decision counts. Approvers are looked up again at
  each step, so role changes are picked up.

**Decisions:**

- **Who approves a deadline:** these people set due dates as approved directly:
  - workspace and project admins;
  - project leads, Project Managers and CTOs;
  - teamspace leads and directors.

  Anyone else's change goes through but is recorded as pending, and their teamspace lead gets an "approve this date
  change" notification. The due date someone sets when _creating_ an item is approved automatically.

- **Rejection:** each approver can **Return** the case (back to the developer to improve the justification; a
  comment is required) or **Reject** it (final: the delay is recorded as _unjustified_; a comment is required).
  After 2 returns, only Approve or Reject remain. An unjustified delay counts against on-time delivery in performance
  points; a justified one doesn't. No other automatic penalty.
- **Grace period:** none. An item is overdue the day after its due date, as the dashboard counts it today. A
  workspace setting (default 0 days) allows one later without code changes.
- **Time limits:** the developer has 2 working days to submit and each approver 2 working days to decide (Mon–Fri,
  using the existing calendar helper). After that the case escalates one level and the next level is notified.
- **Missing role:** the step is recorded as "skipped, no team lead" (or director). If there's no CTO, the last
  existing level's approval is final.
- **Self-approval:** never allowed. A developer who is also the lead goes straight to the director.
- **One person, several roles:** one decision covers every consecutive step that person holds. It's recorded as one
  row per step, so the log still shows each level.
- **Several assignees:** one case each. **Assignee removed or deactivated:** the case stays open and is reassigned
  to the current assignee if there is one. **Deadline extended mid-case:** the case stays tied to the date that was
  missed.
- **On hold:** items in the internal on-hold, third-party on-hold or parked states are left out while they're there.
- **At launch:** no cases for items that are already overdue. Only deadlines missed after the setting is switched
  on count, so people aren't buried on day one. Existing overdue items still show on the dashboard as today.
- **"Product":** there's no product concept in the app. In v1 "product" = project. If KP means a group of
  projects, that's a later, separate addition.

**Notifications** (new "deadline" category; in-app, email and Telegram, following the existing settings):

- **Case opened:** the developer and the teamspace lead.
- **Justification submitted:** the next approver.
- **Decision made:** the developer and the earlier approvers.
- **Time limit passed:** the next level up.
- **Daily summary** for directors and CTOs: every case or overdue item unresolved for over 7 days.

Telegram Approve/Reject buttons come later. A comment is required, so the bot needs a reply step.

**History (kept permanently, added 2026-11-27 at KP's request):**

- **Rows are only ever added.** No API edits or deletes a decision row or a deadline-history row. A resubmitted
  justification is a new row, and every earlier version stays readable.
- **History outlives the work item.** Cases and history keep the work item's identifier and name as text, and the
  link to the work item becomes empty if it's deleted. So the nightly hard-delete job and archiving never wipe an
  approval trail.
- **Nothing trims it.** The activity-log trimming job doesn't touch these tables.
- **Times** are stored in UTC and shown in the viewer's time zone.
- **Who sees it:**
  - the developer: their own cases;
  - approvers: the cases that come to them;
  - directors and CTOs: their teamspaces and projects;
  - workspace admins: everything.
- **CSV export** of cases and decisions for audits comes in Phase 5.

**Screens (decided: one Approvals page for everyone, not one page per role):**
People often hold several roles, and roles change. So the page shows _what is waiting on you_ for every role you
hold, instead of a "Team lead page", a "Director page" and so on.

- **"Approvals" in the workspace sidebar** (next to Inbox and Your work), with a count of items waiting on you.
  It only shows for people who hold an approver role (teamspace lead, director, CTO, workspace admin) or who have a
  case of their own.
- **Tabs on the page:**
  - **Waiting on me:** cases at a step you can decide, each labelled with the role you'd act as. Oldest first; the
    ones past their time limit are marked.
  - **My delays:** the developer's own cases. Justify, see where each one stands, and resubmit after a Return.
  - **Decided by me:** your past decisions.
  - **All cases:** directors, CTOs and admins only, read-only oversight within their scope. Filters: project,
    teamspace, step, status, developer and date.
  - **Deadline changes:** date changes waiting for approval, for the people who can approve them.
- **Case view** (a side panel, like work item peek):
  - the work item and its link, the developer, the approved deadline, the days late, the justification and its
    category;
  - the full timeline: deadline changes, then each decision with who, the role, the date and time, and the comment;
  - at the bottom, **Approve / Return / Reject** with a required comment, shown only to whoever may act now.
- **On the work item itself:**
  - The developer sees a red banner: "Overdue: a justification is needed", with a **Justify delay** button.
  - An approver sees "Waiting for your approval", with the same actions as the case view.
  - Everyone else sees the case's status.
  - A "Deadline & approvals" section next to Activity shows the same timeline.
- **Notifications** (in-app, email, Telegram) link straight to the case view. The executive dashboard gets a
  "Pending approvals" figure that opens the All cases tab.
- **Settings:** the "Deadline approvals" switch and the grace period, under workspace settings (admins only).

**Dashboards:**

- **Metrics:** on-time delivery rate, overdue items open now, open cases at each step, average days late, justified
  vs. unjustified, how long approvers take, repeat delays per developer, deadline changes per item.
- **Breakdowns:** per employee, teamspace, project (= product).
- **Organization cards:** Total employees, Organizational levels, and Directors / Chiefs-CTOs / Team Leads /
  Developers, each opening its list.

All of these are live queries, so they stay up to date with no extra job.

## 4. Phases

| #   | Piece                                                                     | Commit(s) |
| --- | ------------------------------------------------------------------------- | --------- |
| 0   | Permissions grid (View always on) + equivalence tests                     | 1–2       |
| 1   | Approved deadline + deadline history (no behaviour change)                | 1         |
| 2   | Detection job, delay case, approval flow, API, tests (behind the setting) | 1–2       |
| 3   | Web: justification form, Approvals inbox, work item timeline, settings    | 1–2       |
| 4   | Notifications + escalation + daily summary                                | 1         |
| 5   | Dashboard metrics, organization cards, link to performance points         | 1         |
| 6   | Full test run + local walk-through (section 6)                            | n/a       |

Time: the code itself takes Claude roughly one session for Phase 0 and two or three more for Phases 1–5. The real
pace is set by testing and KP's review.

## 5. What this touches (to watch for breakage)

- **Backend:**
  - `utils/permissions/work_items.py`
  - `app/views/issue/base.py` (create, update, delete, bulk delete)
  - `api/views/issue.py`
  - `app/views/intake/base.py`
  - `app/views/project_team/global_teams.py`
  - `app/views/user/teamspaces.py`
  - `app/views/workspace/executive_dashboard.py`
  - `bgtasks/issue_activities_task.py`, `bgtasks/notification_task.py`
  - `utils/notification_policy.py`
  - `celery.py`
  - new models and migrations from 0172
- **Web:**
  - `components/project-teamspaces/global/*`
  - `components/workspace-roles/use-feature-permissions.ts`
  - about 17 issue components that read the create/move checks
  - the executive dashboard
  - new pages for the inbox and the settings
- **Shared:** `packages/types` (rebuild with `tsdown --no-clean` while the app runs).

## 6. Local test plan (before the MR)

1. Run the full backend suite in Docker plus the new tests; type check `apps/web` and `apps/admin`; lint.
2. Migrations forwards, then back to 0171, then forwards again on the local database. Check that every teamspace's
   grid matches its old level.
3. Restart the app (`./docs/scripts/run.sh --restart`, so Celery reloads too) and open http://localhost:13000.
4. **Permissions:** for each preset, sign in as a member of that teamspace and try create, edit, move and delete on
   one of their own items and on someone else's, from the board, the list, the detail page, peek and bulk delete.
   The buttons shown must match what the server allows.
5. **Deadlines:** with test accounts for developer, lead, director, CTO and admin:
   - switch the setting on and set a due date in the past;
   - run the daily job by hand;
   - walk the case through submit → approve → approve → approve, then again with Return and Reject;
   - check a missing lead, someone holding two roles, the time-limit escalation, and the daily summary;
   - check in-app, email and Telegram messages, then switch the setting off and confirm everything stops.
6. Existing flows unchanged: create and edit as before, intake, the executive dashboard cards, the profile pages,
   Telegram mention notifications.

## 7. Deploying and rolling back (KP's call)

- **Deploy:** MR into `qa`, then KP merges. On the VPS:
  1. back up (`./docs/scripts/setup.sh --export`);
  2. pull;
  3. `./docs/scripts/run.sh --restart --prod`;
  4. check the grids match the old levels;
  5. deadline cases start with deadlines missed from now; the evening report goes out from 18:00 that day (admins can
     turn its channels off in Settings, Notifications beforehand).
- **Rollback:**
  - **The deadline flow or the report misbehaves:** turn off the "Missed deadlines" and "Daily missed-deadline
    report" channels in Settings, Notifications to stop the messages at once; there is no switch for the cases any
    more, so a real fix means a revert (below).
  - **Code problem:** revert the merge and `migrate db 0171`. The new tables are removed, and the old booleans still
    hold every teamspace's level (rule 2).
  - **Data problem:** restore the backup.

## 8. Still KP's call (only if he disagrees with the decisions above)

Everything in sections 2 and 3 marked as a decision can be changed. The ones most worth a second look:

- "own" includes assigned items;
- Reject is final while Return sends the case back;
- 2 working days per step;
- product = project;
- no cases for items already overdue at launch.
