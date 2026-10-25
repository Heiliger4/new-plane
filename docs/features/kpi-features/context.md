# context.md — Engineering KPI Framework

## System Context, Data Schema & State Model

---

## 1. What This System Is

The Engineering KPI Performance Framework is a browser-only single-page application that evaluates individual engineer performance using a multi-dimensional scoring model. It has no backend. All state lives in a JavaScript object in memory for the duration of the browser session.

**Stack:**

- HTML5 / CSS3 / Vanilla JavaScript (ES6+)
- No framework (no React, Vue, Angular)
- No build step (files are served as-is)
- KaTeX (CDN) for math formula rendering
- FontAwesome (CDN) for icons
- Inter + JetBrains Mono (Google Fonts CDN) for typography

**Entry point:** `index.html`  
**Logic:** `app.js` (single IIFE containing all state, calculations, and render functions)  
**Styles:** `styles.css`  
**Simulator:** `kpi_standalone_simulator.html` (standalone, no dependency on app.js)  
**Config view:** `performance-config.html` (mirrors index.html config tab, standalone)

---

## 2. Current File Structure

```
KPI experiment/
├── index.html                      ← Main app (4 tabs)
├── app.js                          ← All logic, state, calculations
├── styles.css                      ← All styles
├── kpi_standalone_simulator.html   ← Standalone math simulator
├── performance-config.html         ← Standalone config view
└── docs/
    ├── PRD.md
    ├── implementation.md
    ├── security.md
    ├── taskList.md
    ├── context.md                  ← This file
    ├── agent.md
    └── ui.md
```

---

## 3. Application Tabs

| Tab ID            | Label                   | Purpose                                     |
| ----------------- | ----------------------- | ------------------------------------------- |
| `tab-leaderboard` | Leaderboard & Scorecard | Ranked engineer list + scorecard drill-down |
| `tab-config`      | Performance Config      | KPI template catalog + version studio       |
| `tab-teamspaces`  | Teamspaces              | Team cards + team lead rating panel         |
| `tab-workitems`   | Work Items & Points     | Task records with weights, dates, bugs      |

Default active tab on load: `tab-leaderboard`

---

## 4. Complete Default State (DEFAULT_STATE)

This is the canonical shape of `appState`. Every field here is live data used by the engine.

### 4.1 KPI Templates (roles)

```
Development Team KPI (isConfigured: true)
  ├── v1.0 (Historical) — enforced 2026-09-01
  └── v2.0 (Active)     — enforced 2026-10-01
      Weights: Delivery 20%, Quality 20%, Testing 15%, Stability 20%, Security 10%, Collab 15%
      Schedule: dayCostRate=2, bonusActive=true, penaltyActive=true

QA & Testing Specialist KPI (isConfigured: false — catalog placeholder)
Product Owner KPI (isConfigured: false — catalog placeholder)
DevOps & Cloud Reliability KPI (isConfigured: false — catalog placeholder)
```

### 4.2 Task Weights

| ID    | Label             | %    | Pts |
| ----- | ----------------- | ---- | --- |
| tw-1  | Trivial           | 10%  | 1   |
| tw-3  | Small             | 30%  | 3   |
| tw-5  | Medium            | 50%  | 5   |
| tw-8  | Large             | 80%  | 8   |
| tw-10 | Very Large / Epic | 100% | 10  |

**Formula:** `points = percentage / 10`

### 4.3 Bug Severities (Read-Only)

| ID   | Severity | Deduction |
| ---- | -------- | --------- |
| bs-1 | Critical | −50%      |
| bs-2 | Major    | −35%      |
| bs-3 | Minor    | −20%      |
| bs-4 | Feature  | −5%       |
| bs-5 | Info     | 0%        |

### 4.4 Collab Rating Tags (Standard Scale)

| ID   | Label             | %    |
| ---- | ----------------- | ---- |
| cr-1 | Excellent         | 100% |
| cr-2 | Strong            | 80%  |
| cr-3 | Satisfactory      | 60%  |
| cr-4 | Needs Improvement | 40%  |
| cr-5 | Unsatisfactory    | 20%  |

Applied to both: Collaboration & Ownership (every 2 weeks) and Engineering Quality (every 15 days).

### 4.5 Teamspaces

| ID   | Name                    | Framework     | Lead         |
| ---- | ----------------------- | ------------- | ------------ |
| ts-1 | Fintech Core API        | Development   | Alex Rivera  |
| ts-2 | QA & Test Automation    | QA            | Sophia Chen  |
| ts-3 | Product Experience      | Product Owner | Marcus Vance |
| ts-4 | Infrastructure & DevOps | DevOps        | David Miller |

### 4.6 Engineers

| ID    | Name                        | Role          | Teamspace |
| ----- | --------------------------- | ------------- | --------- |
| eng-1 | Developer X (Fast Deliver)  | Development   | ts-1      |
| eng-2 | Developer Y (Quality Focus) | Development   | ts-1      |
| eng-3 | Sophia Chen                 | QA            | ts-2      |
| eng-4 | Marcus Vance                | Product Owner | ts-3      |
| eng-5 | David Miller                | DevOps        | ts-4      |

All engineers will have a `ratings` object added (see implementation.md §8).

### 4.7 Work Items

| ID     | Title                                        | Assignee | Weight | Start      | End        | Completed  | QA Bugs | Prod Bugs | Status      |
| ------ | -------------------------------------------- | -------- | ------ | ---------- | ---------- | ---------- | ------- | --------- | ----------- |
| wi-101 | High-Speed Wallet Transfer Microservice      | eng-1    | tw-8   | 2026-09-01 | 2026-09-10 | 2026-09-08 | 1       | 2         | OBSERVATION |
| wi-102 | Secure Settlement Audit Trail Service        | eng-2    | tw-8   | 2026-09-01 | 2026-09-12 | 2026-09-12 | 3       | 0         | COMPLETED   |
| wi-103 | Automated Regression Test Suite for Wallet   | eng-3    | tw-5   | 2026-09-05 | 2026-09-18 | 2026-09-16 | 12      | 0         | COMPLETED   |
| wi-104 | Fintech User Onboarding PRD & Feature Scope  | eng-4    | tw-5   | 2026-09-02 | 2026-09-15 | 2026-09-14 | 0       | 0         | COMPLETED   |
| wi-105 | Kubernetes Cluster Auto-scaling & Monitoring | eng-5    | tw-10  | 2026-09-01 | 2026-09-25 | 2026-09-24 | 0       | 0         | COMPLETED   |
| wi-106 | OAuth2 Refresh Token Security Refactor       | eng-1    | tw-8   | 2026-09-20 | 2026-09-25 | 2026-09-28 | 2       | 1         | OBSERVATION |
| wi-107 | Database Index Optimization & Query Tuning   | eng-2    | tw-5   | 2026-09-15 | 2026-09-26 | 2026-09-25 | 1       | 0         | COMPLETED   |
| wi-108 | Multi-Currency Settlement Gateway (v2.0)     | eng-1    | tw-8   | 2026-10-02 | 2026-10-09 | 2026-10-07 | 0       | 0         | COMPLETED   |

---

## 5. KPI Version Lifecycle

```
NEW TEMPLATE CREATED
       │
       ▼
   v1.0 (Active)  ──── user makes first edit ────▶  v1.1 (Draft)
       │                                                  │
       │                                         user enforces v1.1
       │                                                  │
       ▼                                                  ▼
   v1.0 (Historical) ◀────────────────────────  v1.1 (Active)
```

State transitions:

- `draft` → `active` : via "Enforce This Version" (requires weight sum = 100%)
- `active` → `historical` : automatic when another version is enforced
- `active` → `draft` (copy) : automatic when editing an active version
- `historical` → `draft` (copy) : automatic when editing a historical version
- `draft` → deleted : if user discards (not yet implemented, future feature)

---

## 6. Score Calculation Flow

```
Engineer selected for evaluation
         │
         ▼
Get all work items for engineer
         │
         ▼
For each work item:
  → resolveVersionForTask(teamspace.kpiFramework, wi.startDate)
  → calculateWorkItemPoints(wi)
    → basePoints = taskWeight.points
    → diffDays = workingDays(endDate, completedDate)
    → bonus/penalty = diffDays × dayCostRate
    → netPoints = max(0, basePoints + bonus - penalty)
         │
         ▼
Aggregate across all work items:
  → totalPoints, onTimeCount, qaBugsTotal, prodBugsTotal
         │
         ▼
Compute 6 raw dimension scores:
  1. dimDelivery  = onTimeRate × 100
  2. dimQuality   = engineer.ratings.quality.score   (team lead, every 15 days)
  3. dimTesting   = max(0, 100 - Σ escapedBugs × severityDeduction)
  4. dimStability = max(0, 100 - p0×25 - p1p2×10)
  5. dimSecurity  = auditPassRate - (critCVECount × 15)
  6. dimCollab    = engineer.ratings.collab.score    (team lead, every 2 weeks)
         │
         ▼
Get active version weights for engineer's KPI framework:
  W1=20%, W2=20%, W3=15%, W4=20%, W5=10%, W6=15%
         │
         ▼
overallKPI = Σ (dimScore_d × W_d / 100)
           = (delivery×0.20) + (quality×0.20) + (testing×0.15)
           + (stability×0.20) + (security×0.10) + (collab×0.15)
```

---

## 7. Key Functions Reference

| Function                                 | File                          | Purpose                                                     |
| ---------------------------------------- | ----------------------------- | ----------------------------------------------------------- |
| `init()`                                 | app.js                        | Bootstrap: setup tabs, filters, modals, handlers, renderAll |
| `renderAll()`                            | app.js                        | Master render — calls all sub-renders                       |
| `calculateWorkItemPoints(wi)`            | app.js                        | Compute netPoints for one work item                         |
| `calculateEngineerScores(eng)`           | app.js                        | Compute all dim scores + overallKPI                         |
| `resolveVersionForTask(roleKey, date)`   | app.js                        | Find which KPI version applies to a task                    |
| `syncRoleActiveWeights(role)`            | app.js                        | Update top-level weight fields from active version          |
| `branchNewDraftVersion(role, baseVer)`   | app.js                        | Auto-create draft on active/historical edit                 |
| `enforceRoleVersion(roleKey, versionId)` | app.js                        | Promote draft to active, demote current active              |
| `autoBalanceAllEnabledInApp(dims, role)` | app.js                        | Normalize enabled weights to exactly 100%                   |
| `disableDimensionAndRedistributeInApp()` | app.js                        | Disable dim, redistribute its weight                        |
| `enableDimensionAndRebalanceInApp()`     | app.js                        | Re-enable dim, rebalance others                             |
| `renderLeaderboard()`                    | app.js                        | Render ranked engineer table                                |
| `renderTeamspaces()`                     | app.js                        | Render teamspace cards + rating panels                      |
| `renderWorkItems()`                      | app.js                        | Render work items table                                     |
| `renderKpiTemplatesListView()`           | app.js                        | Render accordion catalog                                    |
| `renderCardDimensionList()`              | app.js                        | Render dimension config table in studio                     |
| `openVersionDetailStudio()`              | app.js                        | Transition catalog → studio view                            |
| `openScorecardModal(engineerId)`         | app.js                        | Open engineer drill-down modal                              |
| `showToast(type, title, message)`        | app.js                        | Display toast notification                                  |
| `updateSimulatorBreakdown()`             | kpi_standalone_simulator.html | Render all 6 dimension cards + summation                    |

---

## 8. DOM Element IDs Reference

| Element ID                  | Type              | Purpose                                |
| --------------------------- | ----------------- | -------------------------------------- |
| `tab-leaderboard`           | section           | Leaderboard tab content                |
| `tab-config`                | section           | Config Studio tab content              |
| `tab-teamspaces`            | section           | Teamspaces tab content                 |
| `tab-workitems`             | section           | Work Items tab content                 |
| `leaderboard-tbody`         | tbody             | Leaderboard table rows                 |
| `kpi-templates-tbody`       | tbody             | KPI catalog accordion rows             |
| `card-dim-list-tbody`       | tbody             | Dimension config rows in studio        |
| `unified-taskweight-tbody`  | tbody             | Task weight catalog rows               |
| `bug-severity-tbody`        | tbody             | Bug severity read-only rows            |
| `collab-rating-tbody`       | tbody             | Collab rating catalog rows             |
| `teamspace-cards-container` | div               | Grid of teamspace cards                |
| `workitems-tbody`           | tbody             | Work items table rows                  |
| `kpi-catalog-view`          | div               | Catalog front view (default visible)   |
| `kpi-version-detail-view`   | div               | Studio detail view (hidden by default) |
| `modal-workitem`            | div.modal-overlay | Create work item modal                 |
| `modal-teamspace`           | div.modal-overlay | Create teamspace modal                 |
| `modal-dimension`           | div.modal-overlay | Add/edit dimension modal               |
| `modal-scorecard`           | div.modal-overlay | Engineer scorecard drill-down          |
| `modal-create-kpi`          | div.modal-overlay | Create KPI template modal              |
| `wi-weight-tag`             | select            | Task weight dropdown in work item form |
| `filter-teamspace`          | select            | Leaderboard teamspace filter           |
| `filter-role`               | select            | Leaderboard KPI framework filter       |
| `cfg-daycost`               | input[number]     | Day cost rate config                   |
| `cfg-bonus-active`          | input[checkbox]   | Enable early delivery bonus            |
| `cfg-penalty-active`        | input[checkbox]   | Enable overdue penalty                 |
| `toast-container`           | div               | Toast notification host                |
| `sim-calc-breakdown`        | div               | Simulator output container             |

---

## 9. CSS Variables

Defined in `styles.css :root`:

```css
--bg-dark:
  #0b0f19 --bg-card: rgba(22, 30, 49, 0.7) --bg-card-hover: rgba(30, 41, 67, 0.8) --bg-input: rgba(15, 23, 42, 0.8)
    --border-color: rgba(255, 255, 255, 0.08) --primary: #6366f1 /* Indigo — primary actions */ --accent-cyan: #06b6d4
    /* Cyan — delivery, data sources */ --accent-emerald: #10b981 /* Green — success, enabled, quality */
    --accent-amber: #f59e0b /* Amber — warnings, task weights */ --accent-rose: #f43f5e
    /* Rose — errors, bugs, security */ --accent-purple: #a855f7 /* Purple — collab, formulas */ --text-main: #f8fafc
    --text-muted: #94a3b8 --text-dim: #64748b --font-sans: "Inter",
  system-ui --font-mono: "JetBrains Mono",
  monospace --radius-sm: 8px --radius-md: 12px --radius-lg: 18px --radius-xl: 24px;
```

---

## 10. Simulator Context (kpi_standalone_simulator.html)

The simulator is self-contained. It defines:

```javascript
const TEMPLATE = {
  name: "Development Team KPI",
  version: "v2.0",
  dimensions: [6 dims with weights 20/20/15/20/10/15]
}

const SAMPLE = {
  delivery:      180,  // 2 days early → 9pts/5pts = 180%
  quality:        80,  // Team lead "Strong" rating
  testing:        80,  // 1 Minor escaped bug → 100% − 20% = 80%
  stability:     100,  // 0 outages
  security:      100,  // 0 CVEs, 100% SAST
  collaboration:  80   // Team lead "Strong" rating
}
```

Final score: `(180×0.20) + (80×0.20) + (80×0.15) + (100×0.20) + (100×0.10) + (80×0.15) = 110.0 / 100`

The simulator renders 6 dimension cards, each with:

- Left panel: data story (source system, facts, narrative)
- Right panel: math steps (step badges, equations, final weighted contribution)
- Master summation card at the bottom

The simulator has no state management — it calls `updateSimulatorBreakdown()` once on `DOMContentLoaded`.
