# Product Requirements & User Guide — Eaglelion roles, teamspaces, KPIs and privacy

|                 |                                                                                                                               |
| --------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| Version         | 1.0, 17 October 2026                                                                                                          |
| Audience        | Everyone at the company: admins, the C-Suite, directors, team leads, members and guests                                       |
| Source of truth | The application code on `main` at the time of writing. Every rule and formula below is what the system does today, not a plan |
| Owner           | Workspace admins                                                                                                              |

## 1. Purpose

Eaglelion is the company's work platform: projects, work items, sprints, pages, teamspaces, notifications, an executive dashboard, the Griffin AI assistant, and two performance systems (Engineering KPIs and Performance points). This document explains, for each role:

- what the role can do, and what it cannot;
- what is private to a person, what is shared with a team, and what everyone in the workspace can see;
- how teamspaces work and how membership is decided;
- exactly how every KPI score, point and ranking is calculated.

Section 12 lists the gaps and decisions still open.

## 2. How access works, in one page

Access is decided by up to four things, checked in this order. A request must pass every layer that applies; the server checks on every request, so hiding a button is never the only protection.

- **Workspace role (base role).** Every member has one of three base roles: **Admin**, **Member** or **Guest**. This decides the basics: who can create projects, change workspace settings, invite people.
- **Named role and feature permissions.** On top of the base role each person has a named role: one of the built-in roles (Admin, C-Suite, Member, Director, Guest) or a custom role an admin created in _Settings > Roles & permissions_. A named role carries feature permissions (for example _View Analytics_ or _Rate team leads as director_). A custom role always sits on a base role and can never give more than that base allows (guests can only receive guest-safe permissions).
- **Project role.** Inside each project a person is a project **Admin**, **Member** or **Guest**. You see a project's work only if you are a member of it (workspace admins can see every project).
- **Positions.** Three positions add specific powers: **Project lead** (one per project), **Teamspace lead** (one per project teamspace) and **Director** (one per project teamspace; oversees and rates its lead).

Two more things affect what you may do:

- **Your global team** decides whether you may create work items, and which KPI template scores you (section 4).
- **Two-factor authentication** can be required per workspace (section 11). Until a sign-in is confirmed with a code, the workspaces that require it stay locked; the others work normally.

## 3. Roles

### 3.1 Workspace roles at a glance

| Role        | Base role        | In short                                                                                                                                                                                      | Default feature permissions                                                 |
| ----------- | ---------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| Super Admin | (instance)       | Runs the whole installation. The only person who creates workspaces, and can enter any workspace at any time with full Admin rights (each entry is recorded in that workspace's activity log) | Everything an Admin has, in every workspace they enter                      |
| Admin       | Admin            | Runs the workspace: settings, members, projects, roles, security                                                                                                                              | Every permission except the C-Suite's AI assistant                          |
| C-Suite     | Admin            | Everything an Admin can do, plus Griffin, the AI assistant                                                                                                                                    | Every permission, including _Use Griffin_ (only this role can ever hold it) |
| Director    | Member           | A member who oversees teamspace leads and rates them                                                                                                                                          | Rate team leads as director; View everyone's KPI scores; View Analytics     |
| Member      | Member           | Works in the projects they are added to                                                                                                                                                       | View Analytics                                                              |
| Guest       | Guest            | Limited, invited access to specific projects                                                                                                                                                  | None by default (only guest-safe permissions can be granted)                |
| Custom role | Any of the three | Whatever an admin defines                                                                                                                                                                     | The ticked permissions, limited by the base role                            |

The built-in Director role can be deleted; Admin, Member and Guest cannot. Admin-based custom roles hold every permission except the C-Suite-only one.

### 3.2 Feature permissions

| Permission                    | What it allows                                                                                                             | Admin | C-Suite | Director | Member | Guest          |
| ----------------------------- | -------------------------------------------------------------------------------------------------------------------------- | ----- | ------- | -------- | ------ | -------------- |
| View Executive Dashboard      | The Dashboard: project health, sprint and module progress, teamspace workload (limited to projects you can see)            | Yes   | Yes     | No       | No     | Can be granted |
| View Analytics                | The Analytics page: workspace pulse, trends, people and project insights                                                   | Yes   | Yes     | Yes      | Yes    | No             |
| View everyone's KPI scores    | Kept for existing roles: everyone in the workspace except guests already sees the whole leaderboard and anyone's scorecard | Yes   | Yes     | Yes      | Yes    | No             |
| Recalculate KPI scores        | Start a KPI recalculation from the leaderboard                                                                             | Yes   | Yes     | No       | No     | No             |
| Manage KPI templates          | Create templates, edit and enforce versions, manage task weights                                                           | Yes   | Yes     | No       | No     | No             |
| Rate team leads as director   | Be assigned as a teamspace director and rate that teamspace's lead                                                         | Yes   | Yes     | Yes      | No     | No             |
| Assign directors              | Choose the director of each teamspace                                                                                      | Yes   | Yes     | No       | No     | No             |
| Manage Employee of the Month  | Spotlight settings and award pictures                                                                                      | Yes   | Yes     | No       | No     | No             |
| View the activity log         | Every change in the workspace over the last six months, with exports (PDF, Excel, CSV) of up to six months                 | Yes   | Yes     | No       | No     | No             |
| Manage roles & permissions    | Create roles, change their permissions, assign them                                                                        | Yes   | Yes     | No       | No     | No             |
| Use Griffin, the AI assistant | Ask questions about all company data (read-only)                                                                           | No    | Yes     | No       | No     | No             |

Two powers do not come from a permission but from a position: **every teamspace lead and director** may also see everyone's KPI scores and start a recalculation.

Since this release, **Workspace settings open for admins only**. A permission that lives on a settings page (Manage roles, Manage KPI templates, Assign directors, Manage Employee of the Month, View the activity log) can therefore only be used by admin-based roles, even if a custom member role has it ticked (see section 12).

### 3.3 Project roles

| Project role | Can do                                                                                                                               |
| ------------ | ------------------------------------------------------------------------------------------------------------------------------------ |
| Admin        | Everything in the project: settings, members, states, labels, teamspaces (create, edit, set lead and director, add or remove people) |
| Member       | Create and edit work items (if their global team allows), cycles, modules, pages and their own views; comment; see teamspaces        |
| Guest        | See the work items they created (unless the project lets guests see everything), comment, use intake                                 |

Projects are created only by **workspace admins**. Members and guests see **only the projects they belong to**: they join a project when an admin adds them or they accept an invitation to it. Workspace admins see every project and can join any of them. (A project is still marked Public or Secret; today that only matters to admins.)

### 3.4 Positions

| Position       | Set by                                                                                               | Powers                                                                                                                                                                                   |
| -------------- | ---------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Project lead   | Project admins                                                                                       | Configures state timers, overrides tracked time, keeps the code review log                                                                                                               |
| Teamspace lead | Project admins (always a member of the teamspace)                                                    | Rates the other members of the teamspace every 15 days; sees all KPI scores; can start a KPI recalculation; keeps the code review log; receives underperformance flags for their members |
| Director       | People with _Assign directors_ (admins by default); the director needs _Rate team leads as director_ | Rates the teamspace lead every 15 days; sees all KPI scores; can start a recalculation; sees flags for the teamspaces they direct                                                        |

A teamspace lead cannot be removed from the teamspace until another lead is chosen.

## 4. Teamspaces

### 4.1 Two levels

- **Global teams** are workspace-wide teams such as Frontend, Backend or DBA. Admins create them in _Settings > Teamspaces_. Each global team has a **KPI template** (how its people are scored) and a switch **Can create work items**. One global team is the **default**: new workspace members join it automatically.
- **Project teamspaces** are a global team enabled inside one project. They take the global team's name and template. Only people in the global team can be members or the lead of its project teamspaces. A project teamspace has a **lead**, a **director** and **members**. Its work items are the project's work items assigned to at least one of its members.

### 4.2 Who can create work items

- Workspace admins always can.
- Everyone else can if **any** of their global teams allows it.
- Someone in no global team yet follows the default team.
- People whose teams do not allow it can still **move** work items (change their state, reorder them) but cannot create, edit or delete them.

### 4.3 Seeing which teamspaces you belong to

Open **Settings > Profile** (avatar menu): under _Where you belong_ it lists, for each workspace, your role, the projects you're in (and your role in each, or Lead) and your teamspaces. **Settings > Teamspaces** has the teamspace detail: For each workspace you belong to it lists:

- your global teams and the KPI template each one scores you with;
- every project teamspace you are in, the project it belongs to, its size, who leads and directs it;
- your part in each one: **Lead**, **Director** and/or **Member**.

This list shows only your own memberships.

### 4.4 Who manages what

| Action                                                                                 | Who                                                |
| -------------------------------------------------------------------------------------- | -------------------------------------------------- |
| Create, rename, delete global teams; choose their template and _Can create work items_ | Workspace admins                                   |
| Enable a global team in a project; add or remove members; set the lead                 | Project admins                                     |
| Choose a teamspace's director                                                          | People with _Assign directors_ (admins by default) |
| Teamspace views, pages and comments                                                    | Project admins and members (not guests)            |

## 5. What each role does day to day

### 5.1 Member

- Work in your projects: work items, sprints (cycles), modules, pages, views, intake.
- Set a **task weight** on work items (it drives your Delivery score, section 8.3).
- See **your own** KPI scorecard and your place on the leaderboard; see who won Employee of the Month.
- Get notified about work items you follow (section 10); connect Telegram in _Profile settings > Notifications_.
- See your teamspaces in _Profile settings > Teamspaces_.
- Open **Settings > Leaderboard** (avatar menu) for your own scorecard and your place on the leaderboard. Only members of a project teamspace are scored; if you're in none, the leaderboard tells you so.
- Not available: workspace settings, archives, the code review log, other people's scores, the activity log, Griffin. If your team can only move work items, the buttons to create them are not shown.

### 5.2 Teamspace lead

Everything a member does, plus:

- **Rate your members** every 15 days on the rating dimensions (Engineering Quality, Collaboration and any rating dimensions admins added), in the teamspace's ratings panel.
- See everyone's KPI scores and start a recalculation.
- Keep the project's **code review log** (approved reviews earn the reviewer points).
- Receive **underperformance flags** for your members and acknowledge or resolve them.

### 5.3 Director

Everything a member does, plus:

- **Rate the lead** of each teamspace you direct, every 15 days.
- See everyone's KPI scores and start a recalculation.
- See underperformance flags for the teamspaces you direct.
- Open Analytics.

### 5.4 Admin

Everything, including:

- Workspace settings: general, members and invitations, security (two-factor rules), notification policy, announcements, exports, teamspaces, performance and KPI templates, directors, roles & permissions, AI knowledge base, activity log, webhooks.
- Create projects; see every project; see archives; restore or delete archived projects.
- See every export; see every underperformance flag.

### 5.5 C-Suite

Everything an admin does, plus **Griffin**, the AI assistant: questions about all company data, answered read-only (it never changes anything).

### 5.6 Guest

- Sees only the projects they are invited to, and in those only their own work items unless the project allows more.
- No analytics, KPIs, dashboard (unless granted), settings or teamspaces.

### 5.7 Pages: versions, copies and icons

- **Versions are commits.** A page saves itself while you type, but that doesn't make a version. When the page is
  where you want it, open the page's **Info** panel and press **Commit** under _Version history_: what the editor
  shows becomes a version, with your name and the time. Only committed versions appear in the history (up to the 100
  latest per page); you can open any of them and restore it. Committing twice without changes is refused.
- Anyone who can edit the page can commit; people who can only read it see the history but no Commit button.
- **Make a copy** puts the copy in the pages list straight away (no reload).
- **Icons:** hover over a page's icon and press **Remove** to take it away; the icon picker adds a new one.

## 6. Privacy: who can see what

| Information                                                      | Visible to                                                                             |
| ---------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| Your drafts, stickies, notifications and inbox                   | Only you (you can delete your stickies; nobody else can see them)                      |
| Your Telegram connection                                         | You; admins can disconnect it                                                          |
| Your two-factor setup and recovery codes                         | Only you (stored encrypted; admins can reset a lost authenticator, never read it)      |
| Your teamspace list (Profile > Teamspaces)                       | Only you                                                                               |
| Exports                                                          | The person who made them and workspace admins; downloads use links valid for 5 minutes |
| Saved views (workspace and project)                              | Only the person who made them (admins can't see or edit them)                          |
| Private pages                                                    | Only their owner                                                                       |
| Public project pages                                             | Members of the project                                                                 |
| Teamspace pages shared by link                                   | Anyone with the link, until sharing is turned off                                      |
| Work items, sprints, modules                                     | Members of the project (guests: their own items unless the project allows more)        |
| Projects                                                         | Their members; workspace admins see all of them                                        |
| Archived projects                                                | Admins                                                                                 |
| KPI scorecards and leaderboard (Engineering KPIs)                | Everyone in the workspace except guests (the whole leaderboard and anyone's scorecard) |
| Employee of the Month winners                                    | Everyone in the workspace except guests, with their scores                             |
| Classic performance leaderboard, points history, KPI evaluations | Every workspace member, including guests (see section 12)                              |
| Underperformance flags                                           | Admins; the developer's teamspace lead; the teamspace director                         |
| Code review log                                                  | Project leads, teamspace leads and admins                                              |
| Activity log (six months)                                        | Roles with _View the activity log_ (admins)                                            |
| Analytics                                                        | Roles with _View Analytics_ (Admin, C-Suite, Director, Member)                         |
| Executive Dashboard                                              | Roles with _View Executive Dashboard_ (Admin, C-Suite by default)                      |
| Griffin conversations                                            | The C-Suite                                                                            |
| Announcements                                                    | Everyone in the workspace                                                              |

## 7. Notifications at a glance

Covered in section 10; the short version: you are notified about work items you follow, never about your own changes, on the channels (in-app, email, Telegram) the workspace and your settings both allow.

## 8. Engineering KPIs (the KPI framework)

### 8.1 When and what is calculated

- A **calculation run** scores every member of every project teamspace in the workspace for **one calendar month** and stores a snapshot per (member, teamspace).
- Runs happen automatically **every night at 00:00 UTC** for the current month, and on demand from the leaderboard (admins, C-Suite, leads, directors).
- Only one run per workspace at a time (a lock that expires after 30 minutes, so a crashed run never blocks the next one).
- **Only members who belong to a teamspace are scored.** Admins (the C-Suite included), guests, inactive and bot accounts are not scored, and nor are members in no teamspace. Members of a project teamspace are scored there; members of a workspace teamspace (e.g. Frontend) who aren't in one of its project teamspaces are scored across all their work in the workspace, with that teamspace's template.
- Every score is grouped under a **workspace teamspace** (Frontend, Backend...).
- **Teamspace score** = the sum of its members' scores divided by how many members there are (each member counted once, with their best score). Teamspaces are ranked by it on the leaderboard.
- A person in several teamspaces is scored **separately in each**; their **best** score is the one that ranks.

### 8.2 Templates and dimensions

Each global team (and so each of its project teamspaces) uses one **KPI template**. A template is a list of **dimensions**, each with a weight; enabled weights always add up to **100**.

| Template                       | Status                               |
| ------------------------------ | ------------------------------------ |
| Development Team KPI           | Configured (the default)             |
| QA & Testing Specialist KPI    | Listed; no dimensions configured yet |
| Product Owner KPI              | Listed; no dimensions configured yet |
| DevOps & Cloud Reliability KPI | Listed; no dimensions configured yet |

The Development Team KPI dimensions:

| Dimension                  | Weight | Source               | Formula                                                                                  |
| -------------------------- | ------ | -------------------- | ---------------------------------------------------------------------------------------- |
| Delivery & Predictability  | 20%    | Completed work items | sum of net points / sum of base points x 100 (section 8.3)                               |
| Engineering Quality        | 20%    | Lead's rating        | Latest rating (default 80 when not rated yet)                                            |
| Testing & QA Effectiveness | 15%    | Issue tracker        | max(0, 100 - sum of escaped bugs x severity deduction)                                   |
| Production Stability       | 20%    | Incident management  | max(0, 100 - critical x 25 - major x 10 - minor x 5)                                     |
| Security & Reliability     | 10%    | Security scanner     | Average audit pass rate of SAST, DAST and dependency scans (100 when there are no scans) |
| Collaboration & Ownership  | 15%    | Lead's rating        | Latest rating (default 60 when not rated yet)                                            |

Admins can add more dimensions to a template version, reusing any formula; for example a _Communication_ dimension scored by the general **Lead rating** formula (default 60).

**Overall score** = sum over enabled dimensions of (dimension score x weight / 100), rounded to 2 decimals. Dimension scores can exceed 100 (Delivery with early bonuses), so the overall can too.

### 8.3 Delivery points, step by step

For every work item the member is assigned to that reached a **Completed** state during the month:

- **Base points** = task weight percentage / 10. The task weight scale:

| Task weight       | Percentage | Base points | Meant for                                                  |
| ----------------- | ---------- | ----------- | ---------------------------------------------------------- |
| Trivial           | 10%        | 1           | Small config, typo, minor UI or low-risk change            |
| Small             | 30%        | 3           | Contained feature or service change                        |
| Medium (default)  | 50%        | 5           | Feature across several components or with moderate testing |
| Large             | 80%        | 8           | Cross-service feature, significant integration             |
| Very Large / Epic | 100%       | 10          | Major workflow or multi-team capability                    |

- A work item without a weight is scored as **Medium**, and the scorecard warns about it.
- **Schedule variance** = working days between the item's **due date** and the day it was completed. Saturdays and Sundays never count. Early is positive, late is negative; no due date means 0.
- **Bonus** = early days x day cost rate (default rate 2, maximum 10). **Penalty** = late days x rate. Either can be switched off in the template version.
- **Net points** = max(0, base + bonus - penalty).
- **Delivery score** = sum of net points / sum of base points x 100. With nothing completed the dimension has no data and scores 0.

The weights and rules used for an item are those of the template **version** in force on the day the item **started** (or was created), so changing the rules never rewrites past work.

### 8.4 Ratings

- Scale: **Excellent 100**, **Strong 80**, **Satisfactory 60**, **Needs Improvement 40**, **Unsatisfactory 20**.
- Cadence: every **15 days**. The latest rating given on or before the end of the month counts.
- **Teamspace leads rate their members**; **directors rate the teamspace lead**. Nobody rates themselves.
- Until someone is rated, the dimension's default is used (Engineering Quality 80, Collaboration 60, other rating dimensions 60) and the scorecard says so.

### 8.5 External data

Testing, Stability and Security read from the issue tracker, incident management and security scanner configured by the operators (`KPI_<SOURCE>_URL` and `KPI_<SOURCE>_TOKEN`). Responses are cached for an hour. When a system is not configured or does not answer, bundled sample data is used and the run records that source as **mock** or **fallback**, so the leaderboard can show where each number came from.

### 8.6 Template versions

- A template has versions: **draft**, **active** and historical.
- Editing an active version creates a new draft (v2.0, then v2.1...). Editing a draft changes it in place.
- When an edit pushes the enabled weights over 100, the others are rebalanced: edited weights stay as typed and the difference is shared equally among the other enabled dimensions; if they cannot absorb it, everything is scaled to 100.
- **Enforcing** a version from a date makes it govern all work that starts on or after that date.

### 8.7 Worked example

A developer completes three items in a month (Development Team KPI, day cost rate 2):

| Item | Weight        | Base | Due vs done                           | Variance        | Bonus / penalty | Net |
| ---- | ------------- | ---- | ------------------------------------- | --------------- | --------------- | --- |
| A    | Medium        | 5    | Due Friday, done the Wednesday before | +2 working days | +4              | 9   |
| B    | Large         | 8    | Due Monday, done Thursday             | -3 working days | -6              | 2   |
| C    | none (Medium) | 5    | No due date                           | 0               | 0               | 5   |

Delivery = (9 + 2 + 5) / (5 + 8 + 5) x 100 = 16 / 18 x 100 = **88.89**.

Other dimensions: Engineering Quality rated _Strong_ = 80; Testing: one Minor escaped bug = 100 - 20 = **80**; Stability: no incidents = **100**; Security: scans averaging **95**; Collaboration not rated yet = default **60**.

Overall = 88.89 x 0.20 + 80 x 0.20 + 80 x 0.15 + 100 x 0.20 + 95 x 0.10 + 60 x 0.15 = 17.78 + 16 + 12 + 20 + 9.5 + 9 = **84.28**.

### 8.8 Leaderboard and Employee of the Month

- The **leaderboard** (Settings > Leaderboard) lists the month's latest successful run for the whole workspace, **grouped by workspace teamspace**, each person once with their best score and their workspace rank. **Everyone in the workspace except guests sees everyone's scores and scorecards.** Recalculating stays with leads, directors and admins.
- **Employee of the Month** is chosen **per global team**: Frontend people are ranked against Frontend people, Backend against Backend, each by their best score among that team's project teamspaces. The page shows **last month's** winners; until last month has a run, this month's leader is shown as **provisional**. A live top list (size set by admins, default 5) shows this month's standings. Everyone sees the names; scores are shown only to those allowed to see everyone's scores.

## 9. Performance points and classic KPIs (the Performance module)

This older module runs alongside the KPI framework. It is event-driven: it reacts when work items are completed, bugs are logged and reviews are approved.

### 9.1 Classic KPI definitions

Admins define KPIs in _Settings > Performance_ with a target and **performance levels** (score ranges, colours, rewards, and whether a level counts as underperformance). Each time a developer's work item is completed, their KPIs for the month are re-evaluated and the result is frozen as an evaluation.

| Metric               | Score                                                                                                                       | Example                                                         |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------- |
| Task Count           | completed work items / target x 100                                                                                         | target 10, completed 8: 80                                      |
| Task Time Efficiency | average over tracked items of (target time / effective time x 100); the target is the item's own or the KPI's default hours | target 4 h, took 5 h: 80                                        |
| Low Bug Count        | min(150, (acceptable + 1) / (bugs + 1) x 100)                                                                               | acceptable 2: 0 bugs scores 150 (capped), 2 bugs 100, 5 bugs 50 |

- A month with nothing to measure produces no evaluation, so an empty month never reads as underperformance.
- **Bugs** are work items with a bug label (default labels: _bug_, _regression_, _defect_; admins can change them) logged during the month against the developer: assigned to them or to the parent item they own.
- The score's **level** is the matching range with the highest lower bound.

### 9.2 Underperformance flags

When an evaluation lands in a level marked as underperformance, one flag opens per (developer, KPI), unless one is already open. It goes to the developer's teamspace lead. Leads, directors and admins acknowledge and resolve flags.

### 9.3 Points

Admins switch on point rules; each rule awards (or, for penalties, deducts) a fixed number of points. The same event never awards twice.

| Rule                             | When                                                                                               |
| -------------------------------- | -------------------------------------------------------------------------------------------------- |
| Urgent/High Priority Task Closed | An urgent or high-priority work item is completed (every assignee)                                 |
| Task Completed Early             | Effective time is at least the threshold (default 20%) under the target                            |
| On-Time Delivery Streak          | Every N consecutive on-time completions (default 5); on time = completed on or before the due date |
| Code Review Approved             | A review logged in the code review log is approved (the reviewer)                                  |
| Regression Bug Logged Penalty    | A bug-labelled item is logged against completed work (parent or related item): its assignees       |
| Zero Bug Release Shipped         | A release ships with no bug logged against its items (everyone assigned)                           |

### 9.4 Time tracking and state timers

- A project lead chooses a **start state** and a **stop state**. Moving a work item into the start state starts its timer; into the stop state stops it and adds the elapsed time.
- **Effective time** is the tracked time, unless a lead or admin entered a manual override, which then wins. Every change is logged.

### 9.5 Classic leaderboard

Ranks developers for a month by the **average of their latest evaluation scores** across KPIs, then by **points**. It also shows completed items, time efficiency, quality and bug count.

## 10. Notifications

- **Who is notified:** the people following a work item: its assignees, its subscribers (anyone who changes or comments on an item is subscribed to it automatically) and the people mentioned. **Never the person who made the change.** Moving your own item notifies the others who follow it, not you.
- **Kinds of event:** property changes, state changes, completed work items, comments, mentions.
- **Channels:** in-app, email, Telegram.
- **Two switches decide**: the workspace policy (managed by admins) and each person's own settings. Members' own settings are managed by admins; **admins and the C-Suite change their own** in Profile settings > Notifications. In detail: the workspace policy (which kinds of event go out on which channel; Telegram is mentions-only by default) and each member's own settings (which kinds of event they get). A notification is sent on a channel only when both allow it.
- **Telegram:** connect in _Profile settings > Notifications_. Messages go only to people who connected. Disconnecting (or blocking the bot) stops them immediately, including messages already queued.

## 11. Accounts and security

| Rule                                 | Value                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| ------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Session length                       | 8 hours from sign-in, whatever the activity                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| Super Admin (instance admin) session | 15 minutes                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| Password policy                      | At least 8 characters, with an uppercase letter, a lowercase letter, a number and a special character                                                                                                                                                                                                                                                                                                                                                                                                    |
| Wrong passwords                      | After 10 failures in 15 minutes the address is locked for a while                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| Two-factor                           | Per workspace. A workspace admin can require it for its members (Settings > Security), or the instance can require it for everyone. After signing in you can use the workspaces that don't require it straight away; opening one that does asks for your authenticator code, and one code unlocks everything for that sign-in. Data that spans workspaces (activity across workspaces, API tokens, linked accounts, changing your email) also waits for the code. 8 single-use recovery codes are issued |
| Forced password change               | Admins can require a new password, and accounts an admin creates start that way; the account can do nothing else until it is changed                                                                                                                                                                                                                                                                                                                                                                     |
| Sign-in methods                      | Email and password, magic link (email code), and the identity providers the instance enables                                                                                                                                                                                                                                                                                                                                                                                                             |
| Exports                              | Private to their creator and admins; downloads via links that expire after 5 minutes                                                                                                                                                                                                                                                                                                                                                                                                                     |
| Activity log                         | Kept for six months; exports cover today, 7 days, 30 days, 3 months or 6 months                                                                                                                                                                                                                                                                                                                                                                                                                          |

## 12. Known gaps and open decisions

- **Classic performance data is visible to the whole workspace, guests included.** The classic leaderboard, points history and KPI evaluations are readable by any workspace member. The newer KPI leaderboard already limits members to their own scores. Decision needed: apply the same rule to the classic module.
- **Task weights can be set by any project member, including the assignee.** Because the weight drives Delivery points, consider limiting it to leads and admins, or flagging self-set weights.
- **Three templates are empty.** QA, Product Owner and DevOps templates are listed but have no dimensions; teams on them score 0 until admins configure them.
- **External KPI sources use sample data until configured.** Testing, Stability and Security show _mock_ until the issue tracker, incident system and scanner are connected.
- **Settings are admin-only.** A custom _member_ role with a settings permission (Manage roles, Manage KPI templates, Assign directors, Manage Employee of the Month, View the activity log) can no longer use it from the app. Members can also no longer create exports, because Exports is a settings page. Decide whether exports should move out of settings for members.
- **Zero Bug Release points** are ready but are awarded only once the release flow calls them.

## 13. Glossary

| Term              | Meaning                                                                                                              |
| ----------------- | -------------------------------------------------------------------------------------------------------------------- |
| Global team       | A workspace-wide team (Frontend, Backend...) that sets the KPI template and whether its people may create work items |
| Project teamspace | A global team enabled inside a project, with a lead, a director and members                                          |
| Task weight       | How big a work item is (Trivial to Epic); sets its base points                                                       |
| Schedule variance | Working days early (+) or late (-) against the due date                                                              |
| Run               | One KPI calculation for one month                                                                                    |
| Snapshot          | One person's frozen score in one teamspace for one run                                                               |
| Evaluation        | One classic KPI result for one developer, frozen when calculated                                                     |
| Flag              | An underperformance notice sent to a lead                                                                            |
