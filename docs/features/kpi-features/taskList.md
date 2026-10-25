# taskList.md — Engineering KPI Framework

## Ordered Implementation Task List

Tasks are grouped into phases. Complete each phase fully before moving to the next. Prerequisites (Phase 0) must ship first — the scoring engine depends on them.

---

## Phase 0 — Prerequisites (Blocking)

These two features are required for the scoring engine to work correctly. Do not skip.

### P0-1: Task Weight Field on Work Item Form

**File:** `index.html` (modal `#modal-workitem`) + `app.js` (form handler + render)

- [ ] Confirm `<select id="wi-weight-tag">` exists in `#modal-workitem` form body
- [ ] Position it after the Assignee field and before Start Date, in its own `form-group`
- [ ] Label: `Task Weight (Difficulty) *` with required attribute
- [ ] Populate from `appState.taskWeights` in `updateSelectOptions()`:
  - Format each option: `{label} ({percentage}%) — {desc}`
  - Example: `Large (80%) — Cross-service feature, significant integration...`
- [ ] Mark field `required` — block form submission if empty
- [ ] In `workitemForm` submit handler: read `wi-weight-tag` value into `newWorkItem.taskWeightId`
- [ ] Confirm `calculateWorkItemPoints()` correctly reads `taskWeightId` → looks up `appState.taskWeights` → sets `basePoints = tw.points`
- [ ] In `renderWorkItems()`: confirm "Task Weight Tag" column shows `{label} ({percentage}%)` and base point value

**Verification:** Create a new work item, assign Large weight, save → table shows "Large (80%) — 8 pts"

---

### P0-2: Team Lead Rating Panel on Teamspace Cards

**Files:** `app.js` (`renderTeamspaces()`, new `saveTeamspaceRatings()`) + `styles.css` (rating panel styles) + `DEFAULT_STATE.engineers` (add `ratings` field)

- [ ] Add `ratings` field to each engineer in `DEFAULT_STATE.engineers`:
  ```javascript
  ratings: {
    collab:   { score: 80, lastRatedDate: "2026-10-01", ratedBy: "Alex Rivera" },
    quality:  { score: 80, lastRatedDate: "2026-10-01", ratedBy: "Alex Rivera" }
  }
  ```
- [ ] In `renderTeamspaces()`, add a "Rate Members" toggle button to each teamspace card
- [ ] On toggle click: expand a panel below the card stats showing all engineers in that teamspace
- [ ] For each engineer in the expanded panel, render two rows:
  - Row label: engineer name + avatar initials
  - **Collab & Ownership** dropdown (`select.rating-collab-select[data-eng-id]`)
    - Label: "Collab & Ownership" + hint "Every 2 Weeks"
    - Options: Excellent (100%), Strong (80%), Satisfactory (60%), Needs Improvement (40%), Unsatisfactory (20%)
    - Pre-select current `engineer.ratings.collab.score`
  - **Engineering Quality** dropdown (`select.rating-quality-select[data-eng-id]`)
    - Label: "Engineering Quality" + hint "Every 15 Days"
    - Same 5-tag options
    - Pre-select current `engineer.ratings.quality.score`
  - "Last rated: {lastRatedDate}" shown below each dropdown
- [ ] "Save Ratings" button at the bottom of the expanded panel
- [ ] `saveTeamspaceRatings(teamspaceId)` handler:
  - Read all `.rating-collab-select` and `.rating-quality-select` values for this teamspace
  - Update `appState.engineers[idx].ratings.collab.score` and `.quality.score`
  - Set `lastRatedDate` to `new Date().toISOString().split('T')[0]`
  - Call `renderLeaderboard()` to recalculate scores
  - `showToast('success', 'Ratings Saved', 'Team evaluations updated for {teamspaceName}')`
- [ ] In `calculateEngineerScores()`:
  - `dimQuality = engineer.ratings?.quality?.score ?? computedFallback`
  - `dimCollab  = engineer.ratings?.collab?.score  ?? computedFallback`

**Verification:** Open Fintech Core API teamspace → expand Rate Members → change Developer X's Collab to "Excellent" → Save → Leaderboard score updates

---

## Phase 1 — Scoring Engine Corrections

These ensure the engine matches the intended formulas exactly.

### P1-1: Engineering Quality Score Source

**File:** `app.js` — `calculateEngineerScores()`

- [ ] Change `dimQuality` to read from `engineer.ratings.quality.score` (team lead rating) instead of bug-count formula
- [ ] Fallback to `80` (default Strong rating) if `ratings` is not yet set
- [ ] Remove old quality calculation: `Math.max(0, 100 - (qaBugsTotal × minorDeduction) - (prodBugsTotal × criticalDeduction))`

### P1-2: Testing & QA Score — Bug Severity Deductions

**File:** `app.js` — `calculateEngineerScores()`

- [ ] `dimTesting` should use the bug severity deductions formula:
  ```
  dimTesting = max(0, 100 - Σ(N_k × D_k))
  ```
- [ ] If `wi.bugsBySeverity` or `wi.qaEscapedBySeverity` is present, use it
- [ ] Otherwise fall back to: treat all `prodBugs` as Minor (×20%) for a conservative estimate
- [ ] Remove old formula: `Math.max(0, 100 - (qaBugsTotal × 4))`

### P1-3: Collaboration Score Source

**File:** `app.js` — `calculateEngineerScores()`

- [ ] `dimCollab` reads from `engineer.ratings.collab.score`
- [ ] Fallback to `60` (Satisfactory) if not set
- [ ] Remove old formula: `Math.round((dimDelivery + dimQuality) / 2)`

### P1-4: Weekend-Aware Day Difference

**File:** `app.js` — `calculateWorkItemPoints()`

- [ ] Replace the current naive `Math.round((plannedEnd - actualComp) / ms_per_day)` with a working-day counter
- [ ] `countWorkingDays(startDate, endDate)` — counts Mon–Fri days between two dates, excluding weekends
- [ ] Apply the same counter to cross-weekend task splitting logic
- [ ] Ensure a Friday → Tuesday task counts as 3 working days (not 4 calendar days)

---

## Phase 2 — Performance Config Studio Polish

### P2-1: Dimension Weight Editing via Edit Modal

**File:** `index.html` + `app.js`

- [ ] The edit dimension modal (`#modal-dimension`) must include a numeric input for "Benchmark Weight (%)"
- [ ] On save, if the version is Active/Historical → branch new Draft, apply change
- [ ] If Draft → apply in-place
- [ ] Trigger `renderCardDimensionList()` and update live weight status bar

### P2-2: Auto-Balance 100% Button

**File:** `app.js` — `autoBalanceAllEnabledInApp()`

- [ ] Already exists — verify it handles the edge case where all enabled dims have weight = 0 (distribute evenly)
- [ ] Verify integer remainder distribution doesn't leave totals at 99 or 101

### P2-3: Version Enforced Date Display

**File:** `app.js` — `openVersionDetailStudio()`

- [ ] `detail-enforced-date` input shows the enforced date in readable format
- [ ] If status is "draft" and no enforcedDate, show "Not yet enforced"
- [ ] Field is always read-only (no user editing of enforced date)

---

## Phase 3 — Leaderboard & Scorecard Refinements

### P3-1: Scorecard Modal — Reflect New Score Sources

**File:** `app.js` — `openScorecardModal()`

- [ ] "Engineering Quality" row shows: weight%, team-lead-rated score, weighted pts — not bug-derived score
- [ ] "Collaboration & Ownership" row shows team-lead-rated score
- [ ] Add "Last Rated" dates under the quality and collab rows: "Rated by {name} on {date}"
- [ ] "Testing & QA Effectiveness" row shows severity-deduction-based score

### P3-2: Leaderboard Bug Column Header

**File:** `index.html`

- [ ] Rename column header from "Bug Severity Deductions" to "QA / Prod Bugs"
- [ ] Show counts as: `QA: 3 | Prod: 1`

### P3-3: Summary Bar — 4 Metric Cards

**File:** `app.js` — `renderLeaderboard()`

- [ ] Difficulty-wise: average net task points across all engineers
- [ ] Time-wise: percentage of tasks completed on time or early
- [ ] Count-wise: total completed work items
- [ ] Bug-wise: `totalQABugs / (totalQABugs + totalProdBugs) × 100` = pre-release catch rate

---

## Phase 4 — KPI Simulator Sync

### P4-1: Simulator Scores Match Engine

**File:** `kpi_standalone_simulator.html`

- [ ] Update `SAMPLE.quality` to reflect team-lead rating (not bug formula)
- [ ] Update `SAMPLE.testing` to reflect bug severity deductions model
- [ ] Verify master summation total matches what `calculateEngineerScores()` would produce for the same inputs
- [ ] Confirm dimension 2 card shows team-lead rating panel (already done in earlier session)
- [ ] Confirm dimension 3 card shows bug severity breakdown table (already done)

---

## Phase 5 — Bug Severity Detailed Tracking on Work Items

### P5-1: Per-Severity Bug Input on Work Item Form

**File:** `index.html` + `app.js`

- [ ] Replace the single "Escaped Production Incidents" number input with a 4-field severity breakdown:
  - Critical escaped bugs (number, min 0)
  - Major escaped bugs (number, min 0)
  - Minor escaped bugs (number, min 0)
  - Feature/cosmetic escaped bugs (number, min 0)
- [ ] Store as `wi.qaEscapedBySeverity = { critical, major, minor, feature }`
- [ ] Keep backward compatibility: if `wi.prodBugs` exists but `wi.qaEscapedBySeverity` doesn't, treat all as Minor
- [ ] Update `renderWorkItems()` table to show summary: `C:0 M:0 m:1 F:0`

### P5-2: Testing Score Uses Detailed Severity

**File:** `app.js` — `calculateEngineerScores()`

- [ ] Once P5-1 lands, `dimTesting` uses:
  ```
  Σ(wi.qaEscapedBySeverity.critical × 50
  + wi.qaEscapedBySeverity.major    × 35
  + wi.qaEscapedBySeverity.minor    × 20
  + wi.qaEscapedBySeverity.feature  × 5)
  ```
  across all work items for the engineer

---

## Phase 6 — Polish & Stability

### P6-1: Form Reset on Modal Close

**File:** `app.js`

- [ ] All forms reset to empty/default state when modal is closed (not just on submit)
- [ ] `wi-weight-tag` resets to first option on modal open

### P6-2: Toast for All State Changes

**File:** `app.js`

- [ ] Every successful state mutation (create, edit, delete, save, enforce) shows a toast
- [ ] Validation failures show a warning toast (not a browser `alert()`)
- [ ] Replace all remaining `alert()` calls with `showToast()`

### P6-3: Empty State Rendering

**File:** `app.js`

- [ ] Leaderboard empty state: "No engineers match the selected filters"
- [ ] Work items empty state: "No work items yet — create one to begin tracking"
- [ ] Teamspaces empty state: "No teamspaces yet — create one to get started"

### P6-4: Reset Demo Data

**File:** `app.js`

- [ ] Reset button restores full `DEFAULT_STATE` including new `ratings` fields
- [ ] All select dropdowns and filter states reset to "ALL" / default
- [ ] Active tab stays on current tab (no page reload)
