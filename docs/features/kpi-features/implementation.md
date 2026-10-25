# implementation.md — Engineering KPI Framework

## Full Implementation Guide: Formulas, Data Models & Business Logic

---

## 1. Architecture Overview

- **Runtime:** Pure vanilla HTML + CSS + JavaScript, single-page application
- **State:** All data lives in one global `appState` object (deep clone of `DEFAULT_STATE`) inside an IIFE in `app.js`
- **Persistence:** In-memory only — resets on page refresh. "Reset Demo Data" restores `DEFAULT_STATE`
- **Files:**
  - `index.html` — main app shell, all tabs, all modals
  - `app.js` — data model, calculation engine, all render functions, event handlers
  - `styles.css` — all visual styles
  - `kpi_standalone_simulator.html` — standalone simulator page (no app.js dependency)
  - `performance-config.html` — standalone config view (mirrors index.html config tab)

---

## 2. Data Model

### 2.1 appState Structure

```
appState = {
  roles: { [roleKey]: RoleObject },
  dimensions: DimensionObject[],
  collabRatings: CollabRating[],
  scheduleRules: ScheduleRules,
  bugSeverities: BugSeverity[],
  taskWeights: TaskWeight[],
  teamspaces: Teamspace[],
  engineers: Engineer[],
  workItems: WorkItem[]
}
```

### 2.2 RoleObject (KPI Template)

```javascript
{
  name: string,                  // "Development Team KPI"
  desc: string,                  // Short description
  isConfigured: boolean,         // false = catalog-only placeholder
  currentVersion: string,        // e.g. "v2.0"
  delivery: number,              // Active weight % for delivery dim
  quality: number,               // Active weight % for quality dim
  testing: number,               // Active weight % for testing dim
  stability: number,             // Active weight % for stability dim
  security: number,              // Active weight % for security dim
  collaboration: number,         // Active weight % for collab dim
  versions: VersionObject[]      // Full version history
}
```

### 2.3 VersionObject

```javascript
{
  versionId: string,             // "v1.0", "v2.0", "v2.1"
  label: string,                 // "v2.0 (Active Enforced)"
  enforcedDate: string,          // ISO date "2026-10-01"
  status: "active" | "historical" | "draft",
  notes: string,
  dimensions: DimensionObject[], // Full 6-dim config for this version
  scheduleRules: {
    dayCostRate: number,         // Points per day (default: 2)
    bonusActive: boolean,
    penaltyActive: boolean
  }
}
```

### 2.4 DimensionObject

```javascript
{
  id: string,                    // "dim-1" through "dim-6"
  key: string,                   // "Delivery", "Quality", etc.
  label: string,                 // Full display name
  desc: string,                  // Data source description
  formula: string,               // Formula name (see section 4)
  weight: number,                // 0–100, sum of enabled must = 100
  enabled: boolean,              // If false, weight = 0, excluded from score
  isCore: boolean,               // Core dims cannot be deleted
  lastEnabledWeight?: number     // Stored when disabled, restored on re-enable
}
```

### 2.5 TaskWeight

```javascript
{
  id: string,                    // "tw-1", "tw-3", "tw-5", "tw-8", "tw-10"
  label: string,                 // "Trivial", "Small", "Medium", "Large", "Very Large/Epic"
  percentage: number,            // 10, 30, 50, 80, 100
  points: number,                // percentage / 10 → 1, 3, 5, 8, 10
  desc: string                   // Criteria description
}
```

**Default Task Weights:**

| Label             | Percentage | Points | Criteria                                                                  |
| ----------------- | ---------- | ------ | ------------------------------------------------------------------------- |
| Trivial           | 10%        | 1 pt   | Small config, typo, minor UI or low-risk change                           |
| Small             | 30%        | 3 pts  | Contained feature or service change, limited dependencies                 |
| Medium            | 50%        | 5 pts  | Meaningful feature involving several components or moderate testing       |
| Large             | 80%        | 8 pts  | Cross-service feature, significant integration, elevated operational risk |
| Very Large / Epic | 100%       | 10 pts | Major workflow, platform capability, or multi-team enterprise feature     |

### 2.6 WorkItem

```javascript
{
  id: string,                    // "wi-101"
  title: string,
  teamspaceId: string,           // Foreign key → Teamspace
  assigneeId: string,            // Foreign key → Engineer
  taskWeightId: string,          // Foreign key → TaskWeight (REQUIRED)
  startDate: string,             // ISO date "2026-09-01"
  endDate: string,               // ISO date planned end
  completedDate: string,         // ISO date actual completion
  qaBugs: number,                // Count of pre-release QA bugs found
  prodBugs: number,              // Count of escaped production bugs
  bugsBySeverity?: {             // Optional detailed severity breakdown
    critical: number,
    major: number,
    minor: number,
    feature: number,
    info: number
  },
  status: "COMPLETED" | "OBSERVATION" | "IN_PROGRESS",
  collabRating?: number,         // Legacy field — now comes from Engineer ratings
  qaEscapedBySeverity?: {        // Optional: escaped bugs by severity
    critical: number,
    major: number,
    minor: number,
    feature: number
  }
}
```

### 2.7 Engineer

```javascript
{
  id: string,                    // "eng-1"
  name: string,
  role: string,                  // Maps to role key: "Development", "QA", etc.
  teamspaceId: string,           // Foreign key → Teamspace
  avatar: string,                // 2-letter initials
  ratings?: {                    // NEW — stored from teamspace lead panel
    collab: {
      score: number,             // 20, 40, 60, 80, 100 (percentage)
      lastRatedDate: string,     // ISO date
      ratedBy: string            // Team lead name
    },
    quality: {
      score: number,             // 20, 40, 60, 80, 100 (percentage)
      lastRatedDate: string,
      ratedBy: string
    }
  }
}
```

### 2.8 Teamspace

```javascript
{
  id: string,                    // "ts-1"
  name: string,
  description: string,
  kpiFramework: string,          // Maps to role key
  lead: string,                  // Team lead name (display only)
  createdAt: string              // ISO date
}
```

### 2.9 BugSeverity (Read-Only Standard)

```javascript
{
  id: string,
  severity: "Critical" | "Major" | "Minor" | "Feature" | "Info",
  deduction: number,             // 50, 35, 20, 5, 0
  desc: string
}
```

**Standard Deduction Table:**

| Severity | Deduction % | Description                              |
| -------- | ----------- | ---------------------------------------- |
| Critical | −50%        | Escaped production crash / blocker       |
| Major    | −35%        | Significant feature defect or regression |
| Minor    | −20%        | Non-blocking UI alignment or edge case   |
| Feature  | −5%         | Valid scope addition / minor cosmetic    |
| Info     | 0%          | Informational log or clarification       |

### 2.10 CollabRating (5-Tag Standard Scale)

```javascript
{ id: "cr-1", label: "Excellent",          percentage: 100, score: 10 }
{ id: "cr-2", label: "Strong",             percentage: 80,  score: 8  }
{ id: "cr-3", label: "Satisfactory",       percentage: 60,  score: 6  }
{ id: "cr-4", label: "Needs Improvement",  percentage: 40,  score: 4  }
{ id: "cr-5", label: "Unsatisfactory",     percentage: 20,  score: 2  }
```

This same scale is used for **both** Collaboration & Ownership (every 2 weeks) and Engineering Quality (every 15 days).

---

## 3. KPI Version Resolution

When a work item is evaluated, the system resolves which KPI version was active at the time the task started:

```javascript
function resolveVersionForTask(roleKey, taskStartDate) {
  // 1. Get all enforced versions (active + historical) with enforcedDate set
  // 2. Sort by enforcedDate ascending
  // 3. Walk through sorted versions — the latest one whose enforcedDate <= taskStartDate wins
  // 4. Return that version's config (dimensions + scheduleRules)
}
```

**Rule:** Tasks starting before a version's `enforcedDate` evaluate under the prior version. Tasks starting on or after the `enforcedDate` evaluate under that version.

---

## 4. Scoring Formulas (All 6 Dimensions)

### Master Aggregation Formula

```
Overall KPI Score = Σ ( S_d × (W_d / 100%) )
where Σ W_d = 100% (enforced)
```

- `S_d` = raw dimension score (0–100+, uncapped for delivery)
- `W_d` = weight percentage assigned to dimension d in the active version
- Only enabled dimensions contribute (disabled dims have W = 0)

---

### Dimension 1 — Delivery & Predictability

**Formula:** Schedule Day Cost Variance  
**Data Source:** Work item planned start/end dates vs actual completed date  
**Evaluator:** Auto (system)

```
Score = max(0, 100 + (D_early × C_day) - (D_late × C_day))
```

Where:

- `D_early` = max(0, plannedEnd - actualCompleted) in working days
- `D_late` = max(0, actualCompleted - plannedEnd) in working days
- `C_day` = Day Cost Rate (default: 2 pts/day, configured per version)
- Score can exceed 100 (uncapped upside for early delivery)
- Score floors at 0 (cannot go negative)

**Calendar Rules:**

- Weekends (Saturday & Sunday) are excluded from variance calculations
- Tasks that span across a weekend are split into working segments to avoid false late penalties
- Example: Task starts Friday, ends Tuesday → split into Friday (1 day) + Monday–Tuesday (2 days) = 3 working days total

**Point Mapping:**

- Base points come from `taskWeight.points` (e.g. Large = 8 pts)
- Delivery score is expressed as a ratio: `netPoints / basePoints × 100`
- Example: Large task (8 base pts), delivered 2 days early (+4 pts bonus) → net = 12 pts → ratio = 12/8 = 150%

---

### Dimension 2 — Engineering Quality

**Formula:** Team Lead Rating (Every 15 Days)  
**Data Source:** Team Lead submits rating every 15 days via the Teamspace rating panel  
**Evaluator:** Team Lead (for Developers) / Engineering Director (for Team Leads)

```
Score = Rating Percentage (%)
```

Areas evaluated by the team lead:

- Code Quality & Architecture
- Maintainability & Technical Debt
- PR Review Quality & Thoroughness
- Coding Standards & Best Practices Compliance

Rating uses the 5-tag standardized scale: 100%, 80%, 60%, 40%, 20%

**Note:** Engineering Quality is NOT derived from bug counts. Bug counts go into Dimension 3 (Testing). Quality is a holistic architectural and craftsmanship judgement by the team lead.

---

### Dimension 3 — Testing & QA Effectiveness

**Formula:** Bug Severity Deductions Model  
**Data Source:** Issue tracker — escaped bugs by severity on work items  
**Evaluator:** Auto (system)

```
Score = max(0, 100% - Σ(N_k × D_k%))
```

Where:

- `N_k` = count of escaped bugs at severity level k (Critical, Major, Minor, Feature)
- `D_k` = deduction percentage for severity k (50%, 35%, 20%, 5%)
- Baseline starts at 100%
- Each escaped bug deducts its severity percentage from the score

Example:

```
0 Critical (×50%) = 0%
0 Major    (×35%) = 0%
1 Minor    (×20%) = −20%
0 Feature  (×5%)  = 0%
Total Deduction    = −20%
Score              = 100% − 20% = 80%
```

**Escaped bugs** = bugs found in staging or production after QA sign-off (stored as `prodBugs` on work items, or in `qaEscapedBySeverity` for detailed tracking).

---

### Dimension 4 — Production Stability

**Formula:** Escaped Incident Observation Window  
**Data Source:** Production telemetry, outage logs, MTTR incident tickets  
**Evaluator:** Auto (system)  
**Window:** 14-day sprint observation period

```
Score = max(0, 100 - (N_P0 × 25) - (N_P1/P2 × 10))
```

Where:

- `N_P0` = count of critical (P0) outages in the observation window (−25 pts each)
- `N_P1/P2` = count of major (P1/P2) incidents (−10 pts each)

---

### Dimension 5 — Security & Reliability

**Formula:** Security Audit & Vulnerabilities  
**Data Source:** Automated SAST/DAST scanners (e.g. Snyk), dependency audit logs  
**Evaluator:** Auto (system)

```
Score = AuditPassRate% - (N_CriticalCVE × 15)
```

Where:

- `AuditPassRate%` = percentage of security checks passed in automated scan
- `N_CriticalCVE` = count of unpatched High/Critical CVE vulnerabilities (−15 pts each)

---

### Dimension 6 — Collaboration & Ownership

**Formula:** Team Lead Rating (Bi-Weekly, Every 2 Weeks)  
**Data Source:** Team Lead submits rating every 2 weeks at sprint close via the Teamspace rating panel  
**Evaluator:** Team Lead (for Developers) / Engineering Director (for Team Leads)

```
Score = Rating Percentage (%)
```

Rating uses the same 5-tag standardized scale: Excellent 100%, Strong 80%, Satisfactory 60%, Needs Improvement 40%, Unsatisfactory 20%.

Criteria evaluated:

- Peer PR review participation and quality
- Cross-team communication and unblocking
- Technical documentation and knowledge sharing
- Mentorship and architectural initiative
- Culture and team ownership

---

## 5. Calculation Engine Implementation

### 5.1 calculateWorkItemPoints(wi)

```javascript
function calculateWorkItemPoints(wi) {
  // 1. Look up taskWeight by wi.taskWeightId → get basePoints
  // 2. Resolve KPI version for wi.startDate (resolveVersionForTask)
  // 3. Get scheduleRules from resolved version
  // 4. Compute diffDays = Math.round((plannedEnd - actualComp) / ms_per_day)
  //    NOTE: This is a simplified version — production should use working-day calc
  // 5. bonus = diffDays > 0 && bonusActive ? diffDays × dayCostRate : 0
  // 6. penalty = diffDays < 0 && penaltyActive ? abs(diffDays) × dayCostRate : 0
  // 7. netPoints = max(0, basePoints + bonus - penalty)
  // 8. Return { basePoints, netPoints, bonus, penalty, diffDays, resolvedVersionId }
}
```

### 5.2 calculateEngineerScores(engineer)

```javascript
function calculateEngineerScores(engineer) {
  // 1. Get all work items for this engineer
  // 2. For each work item: sum netPoints, qaBugs, prodBugs, track onTime count
  // 3. Compute dim scores:
  //    dimDelivery  = onTimeCount / totalCount × 100
  //    dimQuality   = engineer.ratings?.quality?.score ?? fallback from bug calc
  //    dimTesting   = max(0, 100 - Σ(escapedBugCount × severityDeduction))
  //    dimStability = max(0, 100 - (p0Count × 25) - (p1p2Count × 10))
  //    dimSecurity  = auditPassRate - (critCVECount × 15)
  //    dimCollab    = engineer.ratings?.collab?.score ?? fallback
  // 4. Get active KPI version weights for engineer's teamspace framework
  // 5. overallKPI = Σ(dimScore × weight/100) for all enabled dims
  // 6. Return full score object
}
```

**Important:** When `engineer.ratings` is set (from the team lead panel), those scores take precedence for dims 2 and 6. If no rating exists yet, the system falls back to bug-based approximation for quality and on-time rate average for collab.

### 5.3 Weight Normalization (Auto 100% Redistribution)

When a dimension is disabled:

1. Record its current weight as `lastEnabledWeight`
2. Set its weight to 0 and `enabled = false`
3. Get remaining enabled dimensions and their current weight sum
4. Scale all remaining enabled dimensions proportionally so they sum to exactly 100%
5. Use integer floor + remainder allocation to avoid floating point drift

When a dimension is re-enabled:

1. Restore `lastEnabledWeight` as the target
2. Reduce other enabled dimensions proportionally to make room
3. Ensure total still = 100%

**Invariant:** The sum of enabled dimension weights must always equal exactly 100 before a version can be enforced.

---

## 6. Version Branching Logic

Editing a **Draft** version: edits apply in-place, no new version created.

Editing an **Active** or **Historical** version: the system automatically:

1. Creates a new version with `generateNextVersionId()` (e.g. v2.0 → v2.1)
2. Deep clones the current version's dimensions and scheduleRules as the starting point
3. Sets status = "draft", enforcedDate = ""
4. Appends new version to `role.versions[]`
5. Switches the studio view to the new draft
6. Shows a toast confirming the new version was created

**Enforcement:** A draft becomes active via the "Enforce This Version" button. Requirements:

- Total enabled weight must = 100% exactly
- The current active version is demoted to "historical"
- `role.currentVersion` is updated
- `syncRoleActiveWeights(role)` syncs the top-level weight fields on the role object

---

## 7. Prerequisite: Task Weight on Work Items

### Form Changes Required (modal-workitem in index.html)

Add `wi-weight-tag` select field in the form. It already exists in the current codebase — verify it is positioned and labeled correctly as a required field.

Position in form: after Assignee, before Start Date.

```html
<div class="form-group">
  <label for="wi-weight-tag">Task Weight (Difficulty) *</label>
  <select id="wi-weight-tag" required>
    <!-- populated from appState.taskWeights -->
    <!-- format: "Large (80%) — Cross-service feature..." -->
  </select>
</div>
```

### Table Changes Required (workitems-tbody)

The column "Task Weight Tag" already exists. Ensure it renders:

- Label + percentage: `Large (80%)`
- Base points: `8 pts`

---

## 8. Prerequisite: Team Lead Rating Panel on Teamspaces

### Data Changes

Add `ratings` object to each engineer in `DEFAULT_STATE.engineers`:

```javascript
ratings: {
  collab: { score: 80, lastRatedDate: "2026-10-01", ratedBy: "Sarah Jenkins" },
  quality: { score: 80, lastRatedDate: "2026-10-01", ratedBy: "Sarah Jenkins" }
}
```

### Teamspace Card Changes

Each `.team-card` needs a "Rate Members" expandable section:

```
[Teamspace Card Header]
[Description]
[Stats: Members | Points Earned]
[Lead / Created]
[▼ Rate Members button]
  └── [Engineer 1 row]
        Collab & Ownership (Every 2 Weeks): [Dropdown]
        Engineering Quality (Every 15 Days): [Dropdown]
        Last rated: Oct 13, 2026
  └── [Engineer 2 row]
        ...
  [Save Ratings button]
```

### Dropdown Options for Both Rating Types

```
Excellent         — 100%
Strong            — 80%
Satisfactory      — 60%
Needs Improvement — 40%
Unsatisfactory    — 20%
```

### Save Handler

On save:

1. Read selected values for each engineer
2. Update `appState.engineers[idx].ratings.collab.score` and `.quality.score`
3. Update `lastRatedDate` to today's ISO date
4. Call `renderLeaderboard()` and `renderWorkItems()` to refresh scores
5. Show success toast: "Ratings saved for {teamspace name}"

---

## 9. KPI Simulator (kpi_standalone_simulator.html)

The simulator is a standalone file. It uses a fixed `TEMPLATE` object (Development Team KPI v2.0) and a `SAMPLE` object with scores for Alex Mercer's current sprint. It renders 6 dimension cards, each with a left data-story panel and a right math-steps board, followed by a master summation card.

The simulator has no connection to `appState`. It demonstrates the math independently.

---

## 10. Rendering Architecture

All rendering is done by dedicated `render*()` functions called from `renderAll()`:

```javascript
function renderAll() {
  renderKpiTemplatesListView(); // Tab 2: accordion catalog
  renderCardDimensionList(); // Tab 2: dimension config table
  renderUnifiedTaskWeightTable(); // Tab 2: task weight catalog
  renderBugSeverityTable(); // Tab 2: bug severity read-only table
  renderCollabRatingTable(); // Tab 2: collab rating catalog
  updateSelectOptions(); // Populates all select dropdowns
  renderLeaderboard(); // Tab 1: ranked engineer table
  renderTeamspaces(); // Tab 3: teamspace cards (including rating panel)
  renderWorkItems(); // Tab 4: work items table
  renderAllKaTeXFormulas(); // Renders math equations via KaTeX
}
```

Each render function reads directly from `appState` and writes to the DOM. There is no virtual DOM or framework.
