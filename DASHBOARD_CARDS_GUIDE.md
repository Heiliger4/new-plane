# Executive dashboard summary cards: working guide

> Temporary. This file records the design decisions for the summary cards on the executive dashboard so the build
> stays on track. Don't commit it, and delete it once the cards are built and merged.

Started 2026-11-18 by KP. Updated 2026-11-19: the cards are now **three** (Projects & people, Overdue, On hold), they
sit between the hero banner and the "Needs your attention" / "Project status" row, and each one opens its own page.

## Goal

A row of summary cards on the executive dashboard (Overview tab). The starting point was an external mockup with the
cards Total projects, Team spaces, Overdue projects (CEO intervention), and On hold and third party. We reworked it so
that:

- every card shows content built from data the app has, or from small, clearly named additions;
- all cards share one shape;
- the cards sit side by side in one horizontal row;
- every card can be clicked, and opens a page of its own.

## Where the cards go

On the Overview tab, **between** the two existing blocks:

1. Above: the hero banner ("N of M work items delivered across K projects", "N things need your attention", and the
   Contributors / Needs attention figures).
2. **The new card row goes here.**
3. Below: the row with the "Needs your attention" and "Project status" panels.

Nothing in the hero banner or the panels below changes.

## Final design

```
┌───────────────────────┬───────────────────────┬───────────────────────┐
│ PROJECTS & PEOPLE     │ OVERDUE (red)         │ ON HOLD               │
│ 17 · 64 people        │ 10                    │ 32                    │
│ active projects,      │ work items past due   │ work items on hold    │
│ 18 teamspaces         │                       │                       │
│ ▬▬▬▬▬▬▬▬▬▬▬▬          │ ▬▬▬▬▬▬▬▬▬▬▬▬          │ ▬▬▬▬▬▬▬▬▬▬▬▬          │
│ In progress         9 │ Under a week late   4 │ Internal           18 │
│ Not started         6 │ 1 to 4 weeks late   4 │ Third party         9 │
│ Completed           2 │ Over a month late   2 │ Parked              5 │
│ ───────────────────── │ ───────────────────── │ ───────────────────── │
│ Avg completion    42% │ Projects affected   2 │ Projects affected   4 │
│ People working 9 / 64 │                       │                       │
│ ───────────────────── │ ───────────────────── │ ───────────────────── │
│ View projects & people│ View overdue items    │ View on hold          │
└───────────────────────┴───────────────────────┴───────────────────────┘
```

The numbers are placeholders from KP's mockup.

### The shared card shape

Every card has, top to bottom:

1. A small uppercase label.
2. One big number, with a short line under it saying what it counts.
3. A bar in three parts, in proportion to the three rows below.
4. Three breakdown rows (label on the left, count on the right).
5. A divider and the summary row(s).
6. A divider and a "View …" footer link.

The whole card is clickable (not only the footer link) and goes to the same place as its link.

Only the Overdue card is tinted red (red border, red label, red number and red link); the others stay neutral.
Colours follow the bar parts:

- **Projects & people:** blue = in progress, grey = not started, green = completed. "In progress" count and the
  "9" of "9 / 64" are blue; "Completed" count is green.
- **Overdue:** three red shades, lightest for under a week, darkest for over a month. The 1 to 4 weeks and over a
  month counts are red.
- **On hold:** amber = Internal, purple = Third party, grey = Parked. The Internal count is amber.

## The three cards

### 1. Projects & people

This card merges the earlier Projects and Teamspaces cards.

| Part         | Content                                                     | Source                                                                                                                                                                                            |
| ------------ | ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Big number   | Active projects the viewer can see                          | `project_overview` in `apps/api/plane/utils/executive_dashboard.py` (`visible_project_ids`)                                                                                                       |
| Next to it   | "· N people": all active workspace members                  | `people_overview`, `GET .../dashboard/people/`                                                                                                                                                    |
| Subtitle     | "active projects, N teamspaces"                             | the count of teamspaces (`GlobalTeam`)                                                                                                                                                            |
| Rows         | In progress, not started, completed                         | each project's `status` from `health(stats)`, worked out from its work items (projects have no status field)                                                                                      |
| Summary rows | Average completion; People working now (working / everyone) | the mean of each project's `stats.completion`; working = everyone minus idle minus no project (the People page flags, `personFlags` in `apps/web/core/components/executive-dashboard/people.tsx`) |
| Click        | The Projects page (decided, see below)                      | reuses the existing Projects section                                                                                                                                                              |

Already sent by the projects and people endpoints; front-end work only (or add the people counts to an endpoint so
the Overview doesn't load every person).

**Decided (KP, 2026-11-18, confirmed 2026-11-19): clicking the Projects & people card opens a page that shows only
the Projects section.**

- The page is the existing "Projects" section of the Overview, nothing else: the table with Project, Delivered,
  Current sprint, Sprints, Velocity, Attention, Team and the "Click a project for sprints, modules and teamspaces"
  hint.
- It's a copy of the section, not a redesign. Reuse the existing component, `ProjectsTable` (and the `Panel` around
  it) in `apps/web/core/components/executive-dashboard/overview.tsx`, with the same data
  (`executiveDashboardService.getProjects`, SWR key `DASHBOARD_PROJECTS_<slug>`, already cached).
- Everything keeps working as it does now. Clicking a project row opens the same project detail (sprints, modules,
  teamspaces) as today.
- The only change: the section gets a page of its own. Fit it into the dashboard's existing URL-driven navigation
  in `root.tsx` (a `?section=projects` value next to `people`), with a breadcrumb back to the Overview, rather than a
  new route. `ProjectsTable` is currently a private function in `overview.tsx`, so export it (or move it to its own
  file) so both places use the same component.

### 2. Overdue

| Part        | Content                                                 | Source                                                                                 |
| ----------- | ------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| Big number  | Open work items past their due date                     | `stats.overdue` (`target_date` before today, not done or cancelled)                    |
| Rows        | Under a week late, 1 to 4 weeks late, over a month late | **new:** bucket overdue items by `today - target_date` (1–6 days, 7–30 days, 31+ days) |
| Summary row | Projects affected                                       | projects with `stats.overdue > 0`                                                      |
| Click       | The Overdue page (decided, see below)                   | **new** page and endpoint                                                              |

**Decided (KP, 2026-11-19): clicking the Overdue card opens a page listing projects; a project unfolds to show its
overdue work items.**

- The page lists the projects that have overdue work items (the "projects affected"), one row each, with the
  project's name and its overdue count. Suggested order: most overdue items first.
- Clicking a project unfolds it (an accordion; click again to fold) and lists **all** of that project's overdue
  work items. Each item shows:
  - the work item (identifier and name);
  - its **module(s)**: a work item can be in several modules, so show them all, or "No module";
  - **days overdue**: `today - target_date`, e.g. "12 days";
  - **who it is assigned to**: the assignees, or "Unassigned";
  - its **state**: the state name with its group colour.
- Suggested item order inside a project: most days overdue first.
- Same URL-driven navigation as the Projects page: `?section=overdue`, with a breadcrumb back to the Overview.
- Server: a new endpoint (or a `kind=overdue` workspace-wide list) returning, per visible project, its overdue
  items with module names, days overdue, assignees and state. The MR !13 stat-card filter
  (`dashboard/projects/<id>/items/?kind=overdue`) already filters one project's overdue items and may be reusable
  for the unfolded list.
- Open: whether clicking a work item opens it (the usual work item peek). Not asked for yet.

### 3. On hold

| Part        | Content                                         | Source                                                                                    |
| ----------- | ----------------------------------------------- | ----------------------------------------------------------------------------------------- |
| Big number  | Work items on hold: the total of the three rows | **new:** count of open items in the three built-in On Hold states                         |
| Rows        | Internal, Third party, Parked                   | items in the states with `system_key` `internal_on_hold`, `third_party_on_hold`, `parked` |
| Summary row | Projects affected                               | projects with at least one item in one of those states                                    |
| Click       | The On hold page (decided, see below)           | **new** page and endpoint                                                                 |

**The data now exists** (built on `feat/teamspace-appear-on-dashboard`, 2026-11-19):

- Every project has an **On Hold** state group (`on_hold`, counted as open work) with three built-in states:
  **Internal On Hold**, **3rd Party On Hold** and **Parked**. New projects get them too.
- The three are **locked**: they can be reordered or made the default, but not renamed, recoloured, moved to another
  group or deleted (app API, public API and the States page).
- Each carries a fixed `system_key`: `internal_on_hold`, `third_party_on_hold`, `parked`. **Find them by
  `system_key`, never by name.** Card row → key: Internal → `internal_on_hold`, Third party →
  `third_party_on_hold`, Parked → `parked`.
- A project admin can add more states to the On Hold group; those have no `system_key` and are **not** part of this
  card (so the rows always add up to the big number).

This replaces the earlier proposal (an "On hold" state in the `started` group plus a reason label); no labels or
reason field are needed.

Meaning of the three:

- **Internal On Hold:** waiting on someone inside the company.
- **3rd Party On Hold:** waiting on a vendor or partner.
- **Parked:** deliberately set aside for later, not waiting on anyone.

**Decided (KP, 2026-11-19): clicking the On hold card opens a page listing projects; a project unfolds into three
sections.**

- The page lists the projects that have work items on hold, one row each, with the project's name and its on-hold
  count.
- Clicking a project unfolds it into **three sections, exactly the three states**: **Internal On Hold**, **3rd Party
  On Hold** and **Parked**, in that order, using the state names and colours as defined (look them up by
  `system_key`).
- Each section lists the project's work items in that state. Suggested per item: identifier and name, assignees and
  module(s), the same item row as the Overdue page. Open: whether an empty section is hidden or shows "None".
- Same URL-driven navigation: `?section=on-hold`, with a breadcrumb back to the Overview.
- Server: a new endpoint returning, per visible project, its items in the three locked states grouped by
  `system_key`, plus the counts for the card.

## What was dropped, and why

| Content                                                                | Why it's gone                                                                                           |
| ---------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| Budget $14.2M, Target Q4 finish                                        | the app stores neither                                                                                  |
| 8 in flight / 5 track / 4 risk                                         | replaced by the real project status (in progress, not started, completed)                               |
| 53 workspaces across 7 business units                                  | Eaglelion has one workspace; teamspaces (departments) are the unit                                      |
| 256 contributors, 88% capacity                                         | no capacity data; replaced by the People page figures                                                   |
| 1-Click CEO Intervention                                               | not an action the app has                                                                               |
| Payment gateway API, regulatory clearance, cloud vendor audit, vendors | the app doesn't know whether a blocker is internal or external; covered instead by the On hold states   |
| Separate Teamspaces card (Idle / No teamspace / No project rows)       | merged into Projects & people (2026-11-19): people and teamspace counts sit next to the project figures |

## What exists and what's new

| Card              | Front end                                                         | Server                                                                                                     |
| ----------------- | ----------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| Projects & people | new card; Projects page reusing `ProjectsTable`                   | none, or people counts so the Overview doesn't load every person                                           |
| Overdue           | new card; Overdue page with unfolding projects                    | age buckets; overdue items per project with modules, days overdue, assignees, state                        |
| On hold           | new card; On hold page with unfolding projects and three sections | counts and items per project for the three locked states (by `system_key`); the states themselves are done |

## Build checklist (draft)

- [x] On Hold state group with the three locked states and their `system_key`s.
- [x] Put the card row component in `apps/web/core/components/executive-dashboard/` (reuse what `common.tsx` already
      has), between the hero banner and the "Needs your attention" / "Project status" row.
- [x] Make the row horizontal on desktop; let it wrap to one column on narrow screens.
- [x] Make each whole card clickable, going to its page.
- [x] Projects page (`?section=projects`), reusing `ProjectsTable`.
- [x] Server: overdue age buckets and the overdue items per project.
- [x] Overdue page (`?section=overdue`): projects that unfold to their overdue items.
- [x] Server: on-hold counts and items per project, by `system_key`.
- [x] On hold page (`?section=on-hold`): projects that unfold into Internal On Hold, 3rd Party On Hold and Parked.
- [x] Contract tests for every new count and list, and front-end checks (tsc, oxlint, oxfmt).
- [ ] Try it in the app with KP, then open an MR to `qa`.
- [ ] Delete this file.

## Decision log

1. KP shared the external mockup and asked what each card could show, based on this project.
2. First proposal: Projects, Teamspaces, Overdue (with "Ask Griffin what to do"), Blocked work.
3. KP: "instead of blocked lets just see onhold". On hold became archived projects with unfinished work.
4. KP: lay the cards out horizontally and use only existing data. Griffin button and invented rows removed.
5. KP: show content common to all cards, like the first card. Every card got the same shape (number, bar, 3 rows,
   summary row).
6. KP: change "without a lead" on Teamspaces; On hold should be internal, third party and something else.
7. KP: On hold uses **Parked**, not waiting on client; Teamspaces shows the People page filters.
8. KP: all cards are clickable; record everything here; KP will add integration guidance; delete this file when done.
9. KP: clicking the Projects card opens a page with only the existing Projects section (the table), reusing the
   existing component and behaviour unchanged.
10. (2026-11-19) The On Hold state group and its three locked states (Internal On Hold, 3rd Party On Hold, Parked)
    were built, with `system_key`s for the dashboard.
11. (2026-11-19) KP's new mockup: three cards (Projects & people, Overdue, On hold), placed between the hero banner
    and the "Needs your attention" / "Project status" row. Every card is clickable.
12. (2026-11-19) Projects & people card → the Projects page from decision 9. Overdue card → projects that unfold to
    their overdue items (modules, days overdue, assignees, state). On hold card → projects that unfold into the three
    On Hold states, listing the items in each.

## As built (2026-11-19)

- Server: `GET .../dashboard/overdue/` and `GET .../dashboard/on-hold/` (`overdue_overview`, `on_hold_overview` in
  `apps/api/plane/utils/executive_dashboard.py`); `GET .../dashboard/projects/` also returns `teamspace_count`.
  Age buckets: under a week = 1–6 days, 1 to 4 weeks = 7–30 days, over a month = 31+ days.
- Front end: `summary-cards.tsx` (the card row), `follow-up.tsx` (Overdue and On hold pages), `DashboardProjectsPage`
  in `overview.tsx`; `?section=projects|overdue|on-hold` in `root.tsx`, with an Overview breadcrumb.
- Open questions settled as defaults: work items link to the work item page (as elsewhere on the dashboard); an empty
  On hold state shows "None"; projects are sorted by most items first, overdue items by most days late.

## KP's integration notes

- **Card 1, Projects & people:** opens its own page showing only the existing Projects section, reusing
  `ProjectsTable` as-is. See "1. Projects & people" above.
- **Card 2, Overdue:** opens a page of projects; each unfolds to its overdue work items with their modules, days
  overdue, assignees and state. See "2. Overdue".
- **Card 3, On hold:** opens a page of projects; each unfolds into Internal On Hold, 3rd Party On Hold and Parked,
  exactly the built-in states, each listing its work items. See "3. On hold".
