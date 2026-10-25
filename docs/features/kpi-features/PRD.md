# PRD.md — Engineering KPI Performance Framework

## Product Requirements Document & Acceptance Criteria

**Product:** EagleLion Engineering Performance Framework  
**Version:** v2.0  
**Owner:** EagleLion System Technology PLC  
**Type:** Feature Addition to Existing Platform

---

## 1. Product Overview

The Engineering KPI Performance Framework is a **feature addition** to the existing EagleLion platform that provides transparent, formula-driven performance measurement for engineering teams. It calculates a single 0–100+ point score from six weighted dimensions, driven by:

- Real work item data (from existing work management system)
- External API integrations (issue tracker, monitoring, security scanners)
- Periodic leadership ratings (Team Lead → Members, Director → Team Leads)

**Important:** This is NOT a standalone system. It integrates into the existing platform as a new module under the Performance/Analytics section.

---

## 2. Organizational Hierarchy & Roles

### 2.1 Role Structure

```
Admin
  └─ Directors (by Department: QA Director, Backend Director, DevOps Director, etc.)
      └─ Team Leads (per Project/Teamspace)
          └─ Engineers/Members (can span multiple projects)
```

### 2.2 Role Definitions

| Role                | Responsibilities                                                                                          | Can Rate          | Rated By  |
| ------------------- | --------------------------------------------------------------------------------------------------------- | ----------------- | --------- |
| **Admin**           | System configuration, assign Directors to teamspaces, manage global settings                              | N/A               | N/A       |
| **Director**        | Oversees all Team Leads in their department (e.g., QA Director manages all QA Team Leads across projects) | Team Leads        | N/A       |
| **Team Lead**       | Manages engineers within a specific project/teamspace                                                     | Engineers/Members | Director  |
| **Engineer/Member** | Individual contributors, can work on multiple projects simultaneously                                     | N/A               | Team Lead |

### 2.3 Rating Authority

**Both Team Lead → Engineers and Director → Team Leads ratings happen every 15 days:**

- **Team Lead rates Engineers** on:
  - Engineering Quality (every 15 days)
  - Collaboration & Ownership (every 15 days)
- **Director rates Team Leads** on:
  - Engineering Quality (every 15 days)
  - Collaboration & Ownership (every 15 days)

**Rating Cadence:** Every 15 days from the date of the engineer's/team lead's assignment to the project/teamspace.

### 2.4 Multi-Project Engineer Performance

Engineers can work on multiple projects simultaneously (e.g., Backend Engineer in Project 1 AND Project 2).

**Calculation Rule:**

- Performance is calculated **independently per project**
- The **better score** (highest KPI) is used as the engineer's overall performance
- Example:
  ```
  Engineer X:
    - Project A Score: 85/100
    - Project B Score: 92/100
    → Overall Performance: 92/100 (better score wins)
  ```

---

## 3. Data Sources by Dimension

| Dimension                     | Data Source                           | Integration Type  | Mock File                        |
| ----------------------------- | ------------------------------------- | ----------------- | -------------------------------- |
| 1. Delivery & Predictability  | Existing Work Items Module            | Direct (internal) | N/A (already exists)             |
| 2. Engineering Quality        | Team Lead/Director Rating Panel       | Direct (internal) | N/A (manual input)               |
| 3. Testing & QA Effectiveness | Issue Tracker API                     | External API      | `mocks/issueTracker.json`        |
| 4. Production Stability       | Incident Management System API        | External API      | `mocks/productionStability.json` |
| 5. Security & Reliability     | Security Scanner API (SAST/DAST/Snyk) | External API      | `mocks/securityReliability.json` |
| 6. Collaboration & Ownership  | Team Lead/Director Rating Panel       | Direct (internal) | N/A (manual input)               |

### 3.1 External API Requirements

**Issue Tracker API** (for Testing & QA Effectiveness):

- **Endpoint:** `GET /api/v1/issues/developer/{developerId}`
- **Required Fields:** `issueId`, `developerId`, `severity`, `status`, `createdDate`, `resolvedDate`
- **Severity Levels:** Critical, Major, Minor, Feature, Info
- **Note:** Bugs are attached to the developer, NOT to specific work items
- **Authentication:** Bearer token
- See `mocks/issueTracker.json` for full schema

**Incident Management API** (for Production Stability):

- **Endpoint:** `GET /api/v1/incidents/engineer/{engineerId}`
- **Required Fields:** `incidentId`, `engineerId`, `workItemId`, `priority`, `severity`, `detectedDate`, `resolvedDate`, `mttr`, `impactedUsers`
- **Priority Levels:** P0 (Critical), P1 (Major), P2 (Minor), P3 (Low)
- **Observation Window:** 14 days rolling from task completion
- **Authentication:** Bearer token
- See `mocks/productionStability.json` for full schema

**Security Scanner API** (for Security & Reliability):

- **Endpoint:** `GET /api/v1/security/engineer/{engineerId}`
- **Required Fields:** `scanId`, `engineerId`, `workItemId`, `scanType`, `auditPassRate`, `vulnerabilities`, `scanDate`
- **Scan Types:** SAST, DAST, Dependency Audit, Infrastructure Scan
- **Vulnerability Severities:** Critical, High, Medium, Low
- **Authentication:** Bearer token
- See `mocks/securityReliability.json` for full schema

**Mock JSON Files Location:** `/mocks/` folder contains sample API responses for development and testing

---

## 4. Performance Calculation Strategy

### 4.1 Calculation Execution Model

Performance scores are **NOT calculated on every page load**. Instead, calculations run via:

1. **Manual Trigger:** "Recalculate KPI Scores" button at top of Performance page
2. **Scheduled Cron:** Every midnight (00:00:00 server time) automatic recalculation

### 4.2 Mutex Locking & Process Safety

**Critical Requirement:** Only ONE calculation process can run at a time.

**Lock Mechanism:**

```
IF cron job is running:
  → Manual button shows "Calculation in Progress..." (disabled)
  → Click attempt shows toast: "KPI calculation already in progress via scheduled job. Please wait."

IF manual calculation is running:
  → Cron job skips execution with log: "Manual calculation in progress, skipping cron run"
  → Manual button disabled until completion

WHEN calculation completes:
  → Release lock
  → Show toast notification: "KPI scores updated successfully"
  → Refresh leaderboard view automatically
```

**Implementation:**

- Use database-level lock (e.g., `SELECT ... FOR UPDATE` or Redis lock with TTL)
- Lock key: `kpi_calculation_lock`
- Lock TTL: 30 minutes (safety timeout in case process crashes)
- Lock includes: `processId`, `startTime`, `triggerType` (cron/manual)

### 4.3 Calculation Process Flow

```
1. Acquire Lock
   └─ IF lock exists → Abort with appropriate message
   └─ IF lock acquired → Proceed

2. Fetch All Data
   ├─ Load all engineers
   ├─ Load all work items
   ├─ Call Issue Tracker API (batch request)
   ├─ Call Incident Management API (batch request)
   └─ Call Security Scanner API (batch request)

3. Calculate Scores
   ├─ For each engineer:
   │   ├─ Calculate 6 dimension scores
   │   ├─ Apply dimension weights
   │   └─ Compute overall KPI score
   └─ Handle multi-project engineers (keep best score)

4. Persist Results
   ├─ Update engineers table with new scores
   ├─ Log calculation metadata (timestamp, duration, record count)
   └─ Store dimension breakdown for scorecard drill-down

5. Release Lock & Notify
   ├─ Release mutex lock
   ├─ Send notification (toast/webhook)
   └─ Invalidate cached leaderboard data
```

### 4.4 UI Components

**Recalculate Button:**

```html
<button id="recalculate-kpi-btn" class="btn btn-primary">
  <i class="fa-solid fa-rotate"></i> Recalculate KPI Scores
</button>
```

**States:**

- **Idle:** Blue, clickable, icon static
- **Running:** Gray, disabled, icon spinning, text: "Calculating..."
- **Locked (cron running):** Gray, disabled, text: "Scheduled calculation in progress"

**Lock Status Indicator:**

```html
<div class="calculation-status-badge">
  <span class="status-dot"></span>
  <span id="calc-status-text">Last calculated: 2 hours ago</span>
</div>
```

- Green dot: Idle, ready to calculate
- Yellow dot: Calculation in progress
- Red dot: Calculation failed, retry available

### 4.5 Error Handling

**API Timeout:**

- If any external API takes > 30 seconds → log error, use cached/mock data for that dimension
- Continue calculation with partial data
- Flag affected engineers with warning badge

**Database Lock Timeout:**

- If lock acquisition fails after 10 retries (1 second apart) → abort
- Show toast: "Another calculation is in progress. Please try again in a few minutes."

**Process Crash Recovery:**

- Lock TTL (30 minutes) ensures stale locks auto-expire
- On next calculation attempt, check lock age:
  - If > 30 minutes → force release lock, log warning, proceed
  - If < 30 minutes → respect lock, abort

### 4.6 Cron Job Specification

**Schedule:** Every day at 00:00:00 (midnight, server timezone)

**Cron Expression:** `0 0 * * *`

**Implementation (pseudo-code):**

```javascript
// Scheduled job runner
cron.schedule("0 0 * * *", async () => {
  console.log("[CRON] Starting scheduled KPI calculation");

  const lockAcquired = await tryAcquireLock("kpi_calculation_lock", {
    processId: "cron_midnight",
    triggerType: "scheduled",
  });

  if (!lockAcquired) {
    console.warn("[CRON] Lock already held, skipping this run");
    return;
  }

  try {
    await calculateAllKPIScores();
    console.log("[CRON] KPI calculation completed successfully");
  } catch (error) {
    console.error("[CRON] KPI calculation failed:", error);
  } finally {
    await releaseLock("kpi_calculation_lock");
  }
});
```

---

## 5. Core Modules

| Module                    | Description                                                                    |
| ------------------------- | ------------------------------------------------------------------------------ |
| Leaderboard & Scorecard   | Ranked list of engineers with real-time KPI scores                             |
| Performance Config Studio | KPI template management with versioned dimension weights                       |
| Teamspaces                | Team grouping with mandatory KPI framework attachment + team lead rating panel |
| Work Items & Points       | Task records with weight, schedule dates, bug counts                           |
| KPI Simulator             | Standalone step-by-step math walkthrough of scoring                            |

---

## 5. Prerequisites (Must Be Implemented First)

These two features are required before full scoring works correctly. They are not optional.

### 5.1 Task Weight Assignment on Work Items

**What it is:** Every work item must have a Task Weight tag assigned to it, the same way it has an assignee, start date, and end date. The task weight determines the base point value for the work item.

**Where it lives:** Work item create/edit form (modal) and the work items table view.

**Acceptance Criteria:**

- [ ] The "Create Work Item" modal includes a required "Task Weight" dropdown field positioned alongside Teamspace, Assignee, and dates.
- [ ] The dropdown is populated from `appState.taskWeights` (Trivial 10%, Small 30%, Medium 50%, Large 80%, Very Large/Epic 100%).
- [ ] Each option displays: `{Label} ({percentage}%) — {desc}`.
- [ ] Selecting a task weight stores `taskWeightId` on the work item object.
- [ ] The work items table displays the assigned weight tag and its point value in the "Task Weight Tag" column.
- [ ] If no task weight is selected, form submission is blocked with a validation message.
- [ ] The base points for a work item are derived as: `points = taskWeight.percentage / 10`. Example: Medium (50%) = 5 base points.

### 5.2 Director Role & Assignment

**What it is:** A new role level "Director" that sits above Team Leads. Admins assign Directors to specific teamspaces, and Directors can rate all Team Leads under them.

**Where it lives:** Admin panel → User Management → Assign Director to Teamspaces

**Acceptance Criteria:**

- [ ] User table includes a "Role" column with options: Admin, Director, Team Lead, Engineer
- [ ] Admin can assign a Director to specific teamspaces (representing their department scope)
- [ ] Director login shows "Rate Team Leads" panel for all teamspaces they oversee
- [ ] Director cannot rate Engineers directly (only Team Leads rate Engineers)
- [ ] Director ratings for Team Leads use the same 5-tag scale as Team Lead ratings for Engineers

### 5.3 Team Lead Rating Panel on Teamspaces

**What it is:** Inside each Teamspace card, the team lead (or director for team leads) must be able to rate each member on two dimensions:

- **Collaboration & Ownership** — rated every 15 days
- **Engineering Quality** — rated every 15 days

**Where it lives:** Teamspace tab. Each teamspace card has a "Rate Members" or "Team Evaluations" section that expands to show members with rating dropdowns.

**Acceptance Criteria:**

- [ ] Each teamspace card has a "Rate Members" button or expandable section
- [ ] Expanding it shows a list of all engineers in that teamspace (or team leads if logged in as Director)
- [ ] For each person, two rating dropdowns are shown side by side:
  - **Collab & Ownership** (every 15 days) — uses the 5-tag standardized scale: Excellent 100%, Strong 80%, Satisfactory 60%, Needs Improvement 40%, Unsatisfactory 20%
  - **Engineering Quality** (every 15 days) — uses the same 5-tag scale
- [ ] Each dropdown shows the cadence as a label/hint: "Every 15 Days"
- [ ] The evaluator name (team lead or director) is displayed above the rating section
- [ ] A "Save Ratings" button submits the ratings and updates the person's stored scores
- [ ] The saved rating values feed directly into the scoring engine for dimensions 2 (Engineering Quality) and 6 (Collaboration & Ownership)
- [ ] The last rated date is stored and displayed next to each rating (e.g., "Last rated: Oct 13, 2026")
- [ ] Ratings persist within the session (stored in `appState.engineers[].ratings` or `appState.teamLeads[].ratings`)

---

## 6. Functional Requirements

### 6.1 Leaderboard

- [ ] Engineers are ranked by overall KPI score, highest first.
- [ ] Multi-project engineers show their **best score** across all projects.
- [ ] Filters work for Teamspace, KPI Framework, and Period.
- [ ] Summary bar shows: Avg Task Weight Points, On-Time Rate, Completed Work Items, QA Catch Rate.
- [ ] Each row shows: Rank, Engineer name + role, Project(s), Difficulty pts, Time score, Count, Bug Severity Deductions, Total Points, KPI Score, Scorecard button.
- [ ] Clicking "Scorecard" opens the engineer drill-down modal showing per-project breakdown if multi-project.

### 6.2 Scorecard Modal

- [ ] Shows 4 lifecycle metrics: Difficulty-wise, Time-wise, Count-wise, Bug-wise.
- [ ] Shows 6-dimension breakdown table with weight %, raw score, and weighted points per dimension.
- [ ] **If multi-project engineer:** Shows a project selector dropdown at the top to switch between project scorecards.
- [ ] Shows day cost rate and total net points summary.
- [ ] Shows data source badges for each dimension (Work Items, Team Lead Rating, Issue Tracker API, Monitoring API, Security API).

### 6.3 KPI Templates & Version Catalog

- [ ] Catalog shows all KPI templates in an accordion table.
- [ ] Configured templates (with versions) are expandable — clicking the row toggles version sub-rows.
- [ ] Each version sub-row is clickable and opens the full Configuration Studio.
- [ ] The studio allows editing dimension weights, enabling/disabling dimensions, schedule day cost rules.
- [ ] Saving changes to an Active or Historical version automatically branches a new Draft version.
- [ ] A Draft version can be promoted to Active ("Enforce") only if total enabled weights = exactly 100%.
- [ ] When a version is enforced, the previous Active version is demoted to Historical Archive.
- [ ] The "Development Team KPI" template cannot be deleted (it is the system default).

### 6.4 Work Items

- [ ] Work items are listed in a table with all key fields visible.
- [ ] Each work item shows the resolved KPI version badge (which version's rules were applied).
- [ ] Creating a work item requires: Title, Teamspace, Assignee, Task Weight, Start Date, End Date.
- [ ] Completed Date is optional but required to calculate day cost variance.
- [ ] Bug counts are fetched from Issue Tracker API (not manually entered).
- [ ] Incidents are fetched from Monitoring API (not manually entered).
- [ ] Security scan results are fetched from Security Scanner API (not manually entered).
- [ ] Status options: Completed, In 30-Day Observation, In Progress.

### 6.5 Teamspaces

- [ ] Each teamspace card shows: Name, Description, Lead, Director (if assigned), KPI Framework badge, Member count, Total team points, Created date.
- [ ] Creating a teamspace requires selecting a KPI Framework (mandatory).
- [ ] Admin can assign a Director to a teamspace.
- [ ] Team lead rating panel (per AC 5.3 above) for Engineers.
- [ ] Director rating panel (same UI, different targets) for Team Leads.

### 6.6 External API Integration

- [ ] **Issue Tracker API:** Fetch bugs for Testing & QA Effectiveness dimension.
- [ ] **Incident Management API:** Fetch production incidents for Production Stability dimension.
- [ ] **Security Scanner API:** Fetch SAST/DAST/dependency audit results for Security & Reliability dimension.
- [ ] All API calls include Bearer token authentication.
- [ ] Fallback to mock JSON files (`/mocks/*.json`) when API is unavailable or in development mode.
- [ ] Show API connection status indicator in Performance Config tab.

---

## 7. Non-Functional Requirements

- The KPI module integrates into the existing platform architecture (not standalone).
- All data persists in the platform's existing database (not in-memory).
- External API calls are cached for 1 hour to reduce load.
- The app must render correctly at viewport widths ≥ 1024px.
- All modals must be accessible via keyboard (Escape key closes modals).
- Toast notifications auto-dismiss after 3.5 seconds.
- API request failures show user-friendly error messages with retry options.

---

## 8. Acceptance Criteria Summary

### Must Pass Before Release

| #     | Criteria                                                                                 |
| ----- | ---------------------------------------------------------------------------------------- |
| AC-01 | Task Weight dropdown present and required in Create Work Item modal                      |
| AC-02 | Task weight correctly maps to base point value (percentage / 10)                         |
| AC-03 | Work items table displays assigned weight tag                                            |
| AC-04 | Director role exists with ability to rate Team Leads                                     |
| AC-05 | Admin can assign Directors to teamspaces                                                 |
| AC-06 | Team lead rating panel visible on each teamspace card for Engineers                      |
| AC-07 | Director rating panel visible for Team Leads (when logged in as Director)                |
| AC-08 | Both Collab and Engineering Quality dropdowns present with correct 5-tag scales          |
| AC-09 | Ratings stored on person record and feed into scoring engine                             |
| AC-10 | Overall KPI score correctly computed from 6 weighted dimensions                          |
| AC-11 | Multi-project engineer performance calculated independently per project, best score wins |
| AC-12 | Total dimension weights always sum to exactly 100% when enforcing a version              |
| AC-13 | Early delivery bonus and overdue penalty calculated correctly (day cost rate × days)     |
| AC-14 | Weekends excluded from day-cost variance calculations                                    |
| AC-15 | Version branching fires automatically when editing Active or Historical version          |
| AC-16 | Issue Tracker API integration working, fallback to mock JSON                             |
| AC-17 | Incident Management API integration working, fallback to mock JSON                       |
| AC-18 | Security Scanner API integration working, fallback to mock JSON                          |
| AC-19 | API connection status visible in Performance Config tab                                  |
| AC-20 | KPI Simulator renders correct step-by-step math matching the scoring engine              |
| AC-21 | Leaderboard ranked correctly, filters work, scorecard modal opens correctly              |
| AC-22 | Scorecard modal shows project selector for multi-project engineers                       |
| AC-23 | "Development Team KPI" cannot be deleted                                                 |
| AC-24 | Data persists in existing platform database (not in-memory)                              |
