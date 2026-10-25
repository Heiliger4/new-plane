# ui.md — Performance Config Studio

## UI Structure Guide: Layout, Accordions, Modals & Interaction Patterns

This document describes the **Performance Config Studio** UI architecture exclusively — the configuration interface for managing KPI templates, dimensions, weights, formulas, and rules. It does not cover other tabs (Leaderboard, Teamspaces, Work Items).

Focus is on layout types, navigation flows, accordion behaviors, modal structures, and interactive widget patterns for the configuration interface.

---

## 1. Two-View Architecture Overview

The Performance Config Studio operates on a **two-view state machine**:

1. **Catalog View** (default, visible on tab load, id=`kpi-catalog-view`)
2. **Studio Detail View** (hidden by default, id=`kpi-version-detail-view`)

Only one view is visible at a time. Transitioning between views hides one (`display: none`) and shows the other (`display: block`) with no animation.

```
┌────────────────────────────────────────────────────────────────┐
│  [Performance Config Tab Header]                               │
├────────────────────────────────────────────────────────────────┤
│                                                                │
│  VIEW 1: CATALOG (default visible)                            │
│    • KPI Templates Accordion Table                            │
│    • Task Weight Table                                        │
│    • Bug Severity Table                                       │
│    • Collaboration Rating Table                               │
│                                                                │
│  VIEW 2: STUDIO DETAIL (hidden, opened by clicking version)   │
│    • Detail Top Header & Version Actions Banner               │
│    • Full-Width Card Column Stack:                            │
│      - Card 2: 6-Dimension Weight Allocation Configurator     │
│      - Card 3: Calculation Formula Library                    │
│      - Card 4: Task Weight Catalog                            │
│      - Card 5: Schedule Day Cost Rules                        │
│      - Card 6: Bug Severity Config + Collab Rating            │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

---

## 2. VIEW 1: Catalog Front (Default State)

### 2.1 Layout Structure

```
[Section Header]
  └─ "Performance & KPI Configuration Studio"
  └─ Description paragraph

[CARD 1: KPI Templates & Version Catalog — Full Width]
  └─ [Card Header]
       • Title: "1. KPI Templates & Version Catalog"
       • Description
       • [Create New KPI Template btn]
  └─ [Accordion Table]
       • Header row: Framework | Active Weights | Status | Actions
       • Template header rows (expandable/collapsible)
       • Version sub-rows (indented, clickable)

[CARD: Task Weight Catalog — Full Width]
[CARD: Bug Severity Config — Full Width]
[CARD: Collaboration Rating Catalog — Full Width]
```

All four cards are stacked vertically, always visible, no collapse.

---

### 2.2 CARD 1: KPI Templates Accordion Table

**Purpose:** Browse all KPI frameworks and their version history in a single expandable table.

**Layout Type:** Accordion table with clickable header rows and nested version sub-rows.

#### Table Structure

```
┌───────────────────────────────────────────────────────────────┐
│ Framework & Version History  │ Active Weights  │ Status  │ ⚙  │
├───────────────────────────────────────────────────────────────┤
│ [▼] Development Team KPI                                      │ ← Expanded header
│     v1.0 (Historical)                                         │ ← Version sub-row (clickable)
│     v2.0 (Active Enforced)                                    │ ← Version sub-row (clickable)
├───────────────────────────────────────────────────────────────┤
│ [▶] QA & Testing Specialist KPI                               │ ← Collapsed header (no versions)
├───────────────────────────────────────────────────────────────┤
│ [▶] Product Owner KPI                                         │
├───────────────────────────────────────────────────────────────┤
│ [▶] DevOps & Cloud Reliability KPI                            │
└───────────────────────────────────────────────────────────────┘
```

#### Template Header Row

**Visual Components:**

- **Chevron icon** (first column):
  - `▶` when collapsed
  - `▼` when expanded
  - Only visible if `template.isConfigured === true` (has versions)
  - If no versions: chevron hidden or grayed out
- **Template name** (bold, large font)
- **Active weights** column: Shows current active version's weight distribution (e.g., "20/20/15/20/10/15")
- **Status badge:**
  - Configured: green pill "Configured"
  - Unconfigured: gray dashed pill "Catalog Placeholder"
- **Actions column:** Edit / Delete buttons

**Configured vs Unconfigured:**

- **Configured templates:**
  - Solid border
  - White/light background
  - Has versions array with at least one version
  - Chevron is clickable
- **Unconfigured templates:**
  - Dashed border
  - Gray background
  - Empty versions array
  - Chevron not clickable
  - Clicking row shows toast: "This framework is cataloged but not yet configured"

#### Version Sub-Row (Nested)

**Visual Components:**

- **Indented:** padding-left: 2.5rem (or use nested `<tr>` structure)
- **Lighter background:** rgba(255, 255, 255, 0.03)
- **Version label:** "v1.0", "v2.0", "v2.1" (bold, monospace font)
- **Status pill:**
  - Active Enforced: green background, checkmark icon
  - Draft: blue background, draft icon
  - Historical Archive: gray background, archive icon
- **Enforced date:** Small text, muted color, e.g., "Enforced: Oct 1, 2026"
- **Hover state:** Background darkens, cursor becomes pointer

**Interaction:**

- Click anywhere on version sub-row → opens Studio Detail View for that version
- No separate action buttons on version rows (entire row is clickable)

---

### 2.3 Accordion Interaction Pattern

**Default State:**

- All templates collapsed
- Chevron shows `▶` (pointing right)
- No version sub-rows visible

**User clicks template header row:**

```javascript
// Pseudo-code
templateHeaderRow.addEventListener("click", (e) => {
  const template = getTemplateByKey(e.target.dataset.roleKey);

  // Ignore if unconfigured (no versions)
  if (!template.isConfigured || template.versions.length === 0) {
    showToast("info", "Unconfigured Template", "This framework is cataloged but not yet configured");
    return;
  }

  const isExpanded = row.dataset.expanded === "true";

  if (isExpanded) {
    // Collapse: remove version sub-rows from DOM
    row.dataset.expanded = "false";
    chevron.innerHTML = '<i class="fa-solid fa-chevron-right"></i>';
    removeVersionSubRows(row);
  } else {
    // Collapse any other expanded template first (only one at a time)
    collapseAllTemplates();

    // Expand: insert version sub-rows after this header row
    row.dataset.expanded = "true";
    chevron.innerHTML = '<i class="fa-solid fa-chevron-down"></i>';
    insertVersionSubRows(row, template.versions);
  }
});
```

**User clicks version sub-row:**

```javascript
versionSubRow.addEventListener("click", () => {
  const roleKey = versionSubRow.dataset.roleKey;
  const versionId = versionSubRow.dataset.versionId;

  // Transition to Studio Detail View
  openVersionDetailStudio(roleKey, versionId);
});
```

**Key Implementation Notes:**

- Version sub-rows are dynamically inserted/removed on toggle (not hidden with `display: none`)
- Only one template can be expanded at a time
- Clicking a version sub-row immediately transitions to Studio Detail View

---

### 2.4 Other Catalog Tables (Task Weight, Bug Severity, Collab Rating)

These are **static reference tables** displayed below the accordion. Always visible, no collapse.

**Task Weight Table:**

- Shows difficulty tags: Trivial (10%), Small (30%), Medium (50%), Large (80%), Very Large (100%)
- Each row: Tag Name | Weight Percentage | Scope & Criteria
- "Add Weight" button in card header

**Bug Severity Table:**

- Shows severity deductions: Critical (−50%), Major (−35%), Minor (−20%), Feature (−5%), Info (0%)
- Each row: Severity Status | Deduction Percentage | Impact Description
- Read-only badge in card header: "Read-Only Standard"

**Collaboration Rating Table:**

- Shows 5-tag scale: Excellent (100%), Strong (80%), Satisfactory (60%), Needs Improvement (40%), Unsatisfactory (20%)
- Each row: Rating Tag Name | Score Percentage | Evaluator Guidance Criteria
- Note: "Review Cadence: Every 2 Weeks (bi-weekly sprint)"

---

## 3. VIEW 2: Studio Detail (Opened from Version Click)

### 3.1 View Transition Logic

**Opening Studio:**

```javascript
function openVersionDetailStudio(roleKey, versionId) {
  // 1. Hide catalog view
  document.getElementById("kpi-catalog-view").style.display = "none";

  // 2. Show studio view
  document.getElementById("kpi-version-detail-view").style.display = "block";

  // 3. Populate studio with selected version's data
  const role = appState.roles[roleKey];
  const version = role.versions.find((v) => v.versionId === versionId);

  // 4. Fill all fields in studio (header, dimensions, schedule rules)
  populateStudioWithVersion(role, version);

  // 5. No animation, instant transition
}
```

**Closing Studio (Back button):**

```javascript
document.getElementById("btn-back-to-kpi-catalog").addEventListener("click", () => {
  // 1. Hide studio view
  document.getElementById("kpi-version-detail-view").style.display = "none";

  // 2. Show catalog view
  document.getElementById("kpi-catalog-view").style.display = "block";

  // 3. Refresh catalog table (in case version was edited)
  renderKpiTemplatesListView();
});
```

---

### 3.2 Studio Layout: Top Header Banner

```
┌──────────────────────────────────────────────────────────────┐
│ [← Back to KPI Catalog]  Development Team KPI                │
│ [v2.0 badge] [Active Enforced status pill]                   │
│ "Configuring version parameters, dimensions, formulas..."    │
│                                                               │
│ Enforced From: [Oct 1, 2026] (read-only)                     │
│ [Enforce This Version] [Save Version Config] [Delete Template]│
└──────────────────────────────────────────────────────────────┘
```

**Key Elements:**

**Back Button:**

- Always visible top-left
- Icon: left arrow
- Returns to Catalog View on click

**Version Identity Row:**

- Template name (large, bold): "Development Team KPI"
- Version ID badge: pill with colored background, e.g., "v2.0"
- Status pill: "Active Enforced" (green) | "Draft" (blue) | "Historical Archive" (gray)

**Enforced Date Field:**

- Read-only text input
- Shows date when this version was enforced: "Oct 1, 2026"
- If draft and not yet enforced: shows "Not yet enforced"
- Label: "Enforced From:"

**Action Buttons:**

**Enforce This Version button:**

- Only visible if `version.status === "draft"` and total enabled weights = 100%
- Primary style, blue background
- Click: promotes Draft → Active, demotes current Active → Historical

**Save Version Config button:**

- Always visible
- Primary style
- Click triggers version branching logic:
  - If editing Active or Historical → auto-branch new Draft version, apply changes
  - If editing Draft → apply changes in-place

**Delete Template button:**

- Danger style (red border, red text)
- Click: shows confirmation modal, removes entire KPI template from catalog
- Blocked if `roleKey === "Development"` (system default cannot be deleted)

---

### 3.3 Full-Width Card Column Stack

All configuration cards are stacked vertically, full-width, always visible (no collapse).

**Card Order:**

1. **Card 2:** 6-Dimension Weight Allocation Configurator
2. **Card 3:** Calculation Formula Library & Detailed Logic
3. **Card 4:** Task Weight Catalog
4. **Card 5:** Schedule Day Cost Rules
5. **Card 6:** Bug Severity Config + Collaboration Rating Catalog

---

## 4. CARD 2: 6-Dimension Weight Allocation Configurator

**Purpose:** Configure which dimensions are enabled and their percentage weights. Total enabled weights must always equal 100%.

### Layout Structure

```
[Card Header]
  • Title: "2. 6-Dimension Weight Allocation Configurator"
  • [Add Dimension btn] [Save Dimension Weights btn]

[Description Paragraph]
  "Configure each evaluation dimension. Use Enable/Disable buttons..."
  "Auto 100% Redistribution: When you disable any dimension, its freed weight
   is redistributed proportionally to all remaining enabled dimensions so that
   the total sum always strictly equals 100%."

[Live Weight Status Bar]
  • Total Allocated Weight: [pill showing sum]
  • Status message: "Strict 100% Normalization Active"
  • [Auto-Balance 100% btn]

[Dimension Config Table]
  Header: Dimension Name | Status | Key Tag | Benchmark Weight | Actions
  [6 rows, one per dimension]
```

### Live Weight Status Bar

**Purpose:** Shows real-time sum of enabled dimension weights.

**Components:**

- **Progress visual:** Optional colored bar filling 0–100%
- **Sum badge/pill:**
  - **Valid state:** Green pill "100% Valid ✓" when sum = 100 exactly
  - **Invalid state:** Red pill "Invalid (sum%)" when sum ≠ 100
  - Example: "Invalid (95%)" or "Invalid (105%)"
- **Status message:** "Strict 100% Normalization Active" (green text when valid)
- **Auto-Balance button:** Secondary style button, triggers redistribution

**Auto-Balance 100% Logic:**

```javascript
function autoBalanceAllEnabledInApp() {
  const enabled = dimensions.filter((d) => d.enabled);
  if (enabled.length === 0) return;

  // Target weight per dimension
  const targetWeight = 100 / enabled.length;

  // Distribute with integer floor + remainder allocation
  enabled.forEach((d, idx) => {
    d.weight = Math.floor(targetWeight);
  });

  // Allocate remainder to first N dimensions
  const remainder = 100 - Math.floor(targetWeight) * enabled.length;
  for (let i = 0; i < remainder; i++) {
    enabled[i].weight += 1;
  }

  // Example: 6 dims → 100/6 = 16.666...
  // → 4 dims get 17%, 2 dims get 16% → sum = 100%
}
```

### Dimension Config Table

**Table Columns:**

1. **Dimension Name:** "Delivery & Predictability", "Engineering Quality", etc.
2. **Status:** Pill badge showing "Enabled" (green) or "Disabled" (gray)
3. **Key Tag:** Short identifier like "Delivery", "Quality", "Testing"
4. **Benchmark Weight:** Percentage value, e.g., "20%"
5. **Actions:** Edit | Disable (or Enable if disabled)

**Row Example (Enabled Dimension):**

```
| Delivery & Predictability | [Enabled pill] | Delivery | 20% | [Edit] [Disable] |
```

**Row Example (Disabled Dimension):**

```
| Engineering Quality | [Disabled pill] | Quality | 0% | [Edit] [Enable] |
```

### Dimension Row Interactions

**Edit Button:**

- Opens `#modal-dimension` modal pre-filled with dimension data
- User can edit: Name, Key, Weight, Formula, Description
- On save:
  - If version is Active or Historical → auto-branch new Draft version, apply change, show toast
  - If version is Draft → apply change in-place
  - Recalculate weight status bar

**Disable Button:**

1. Check if this is the last enabled dimension:
   ```javascript
   const enabledCount = dimensions.filter((d) => d.enabled).length;
   if (enabledCount <= 1) {
     showToast("warning", "Minimum 1 Dimension Required", "Cannot disable the last enabled dimension");
     return;
   }
   ```
2. Store current weight: `dimension.lastEnabledWeight = dimension.weight;`
3. Set `dimension.weight = 0` and `dimension.enabled = false`
4. Call `autoBalanceAllEnabledInApp()` to redistribute freed weight across remaining enabled dims
5. Update status bar and table rendering
6. Show toast: "Dimension disabled. Weights redistributed across remaining enabled dimensions"

**Enable Button (shown when dimension is disabled):**

1. Restore `dimension.lastEnabledWeight` as target weight (e.g., 20%)
2. Reduce other enabled dimensions proportionally to make room for the 20%
3. Set `dimension.enabled = true`
4. Call normalization to ensure total = 100%
5. Update status bar and table rendering
6. Show toast: "Dimension enabled. Weights rebalanced"

### Weight Normalization Invariant

The system **always enforces** that the sum of enabled dimension weights = exactly 100%.

**Auto-redistribution on disable:**

- When dimension X (20%) is disabled, that 20% is freed
- Remaining enabled dimensions (e.g., 5 dims with 80% total) are scaled proportionally:
  - Each gets: `currentWeight × (100 / 80)` = `currentWeight × 1.25`
  - Example: Dim A had 15% → becomes 15 × 1.25 = 18.75% → rounded/adjusted to maintain integer sum

**Enforcement on version promotion:**

- The "Enforce This Version" button is **disabled** (grayed out) if sum ≠ 100%
- Click attempt shows toast: "Cannot enforce version. Total enabled weights must equal exactly 100%. Current: {sum}%"

---

## 5. CARD 3: Calculation Formula Library (Informational, Read-Only)

**Purpose:** Display the 6 evaluation dimension formulas and the master scorecard aggregation model.

**Layout Type:** Vertical stack of formula cards, all expanded, no collapse.

### Structure

```
[Card Header]
  • Title: "3. Calculation Formula Library & Detailed Logic"
  • Badge: "Pure Informational Reference"
  • Badge: "6 Scoring Formulas + Master Linear Model"

[Description Paragraph]
  "Official mathematical calculation standards, variable specifications,
   data sources, and operational rules for evaluating engineering performance..."

[Master Scorecard Aggregation Formula Card]
  • Title: "Master Scorecard Linear Aggregation Model"
  • KaTeX-rendered equation: Overall KPI Score = Σ(S_d × W_d / 100%)
  • Variable legend: S_d, W_d, Σ W_d = 100%

[6 Dimension Formula Cards — Vertical Stack]
  1. Delivery & Predictability
  2. Engineering Quality
  3. Testing & QA Effectiveness
  4. Production Stability
  5. Security & Reliability
  6. Collaboration & Ownership
```

### Master Scorecard Formula Card

**Visual:**

- Prominent colored background (purple gradient)
- Border with accent color
- Title: "Master Scorecard Linear Aggregation Model"
- Badge: "Strictly Normalized Σ W = 100%"

**KaTeX Equation:**

```
Overall KPI Score = Σ (S_d × W_d / 100%)   (Σ W_d = 100%)
```

**Variable Legend (below equation):**

- **S_d:** Normalized Dimension Score (0–100+ points, uncapped for delivery)
- **W_d:** Percentage Weight allocated to active dimension (configured in Card 2)
- **Σ W_d:** Auto-normalized to 100%; disabled dimensions excluded (W = 0%)

### Dimension Formula Cards (1–6)

Each formula card has a **two-column grid layout**:

**Left Column: KaTeX Equation + Variable Legend**

- Colored background matching dimension theme
- Main formula rendered with KaTeX
- Variable pills below equation (e.g., "D_early: Early Working Days", "C_day: Day Cost Rate")

**Right Column: Data Source & Mechanics Panel**

- **Data Source:** Where the data comes from (e.g., "Work item planned start & end dates vs. actual completed timestamp")
- **Calculation Rules:** How the formula works (e.g., "Early Bonus: Adds D_early × C_day points when submitted prior to deadline")
- **Benchmark Standards:** Target values (e.g., "Teams aim for ≥ 90% pre-release catch rate")

### Formula Card Example: Delivery & Predictability

**Border Color:** Cyan (#06b6d4)

**Left Column:**

```
[1. Delivery] Schedule Day Cost Variance

KaTeX Equation:
Score = max(0, 100 + (D_early × C_day) - (D_late × C_day))

Variables:
• D_early: Early Working Days
• D_late: Overdue Working Days
• C_day: Day Cost Rate (2.0 pts/day)
```

**Right Column:**

```
Data Source: Work item planned start & end dates vs. actual completed timestamp

Early Bonus: Adds D_early × C_day points when submitted prior to deadline
Overdue Penalty: Deducts D_late × C_day points per delayed working day past target
Calendar Rules: Weekends (Sat/Sun) excluded from variance; cross-weekend tasks split automatically
```

### Formula Card Example: Engineering Quality

**Border Color:** Blue (#3b82f6)

**Left Column:**

```
[2. Quality] Bug Severity Percentage Deductions Model

KaTeX Equation:
Score = max(0, 100% - Σ(N_k × D_k%))

Variables:
• Baseline: 100% Quality Score
• N_k: Count of Severity k Bugs
• D_k: Severity % Deduction
```

**Right Column:**

```
Data Source: Issue Tracker defect records (Severity status & counts)

Severity Deductions:
• Critical: −50%
• Major: −35%
• Minor: −20%
• Feature: −5%
• Info: 0%

Quality Rating: Evaluates net engineering output value after subtracting defect percentage deductions
```

### Interaction: None (Read-Only)

These formula cards are purely informational. No edit buttons, no click actions. They document the math used by the scoring engine.

---

## 6. CARD 4: Task Weight Catalog

**Purpose:** Display the 5 standard difficulty tags for work item weighting.

**Layout:** Simple table, no accordion.

**Structure:**

```
[Card Header]
  • Title: "4. Task Weight Catalog"
  • [Add Weight btn]

[Description]
  "Task difficulty dropdown options for work items (Exact Section 4 PDF model)"

[Table]
  Header: Tag Name | Weight Percentage | Scope & Criteria
  Row 1: Trivial | 10% | Small config, typo, minor UI...
  Row 2: Small | 30% | Contained feature or service change...
  Row 3: Medium | 50% | Meaningful feature involving several components...
  Row 4: Large | 80% | Cross-service feature, significant integration...
  Row 5: Very Large / Epic | 100% | Major workflow, platform capability...
```

**Interaction:**

- "Add Weight" button opens modal to create a new custom weight tag
- Each row can have Edit / Delete buttons (future extensibility)
- Core 5 weights are system standards (cannot be deleted)

---

## 7. CARD 5: Schedule Day Cost Rules

**Purpose:** Configure point adjustments for early delivery and overdue delays.

**Layout:** Two-column grid + guidance note.

**Structure:**

```
[Card Header]
  • Title: "5. Schedule Day Cost Rules"
  • [Save Rules btn]

[Description]
  "Point adjustments for early completion vs overdue delays"

[Grid: 2 columns]
  [Left Column]
    Label: "Day Cost Rate (Pts / Day) *"
    Input: <number> min=0 max=10 step=0.5 value=2
    Hint: "Points added or deducted per working day of schedule variance"

  [Right Column]
    Checkbox: [✓] Enable Early Delivery Bonus (+Pts)
              "Days Remaining × Day Cost Rate"
    Checkbox: [✓] Enable Overdue Deduction (-Pts)
              "Overdue Days × Day Cost Rate"

[System Guidance Note Panel]
  Title: "System Guidance: Weekend Exclusion & Task Splitting Rules"
  • Weekend Exclusion: Schedule variance calculations exclude weekends (Sat & Sun)
  • Cross-Weekend Task Duplication: Tasks spanning Friday→Tuesday split into:
    - Friday (1 day) + Monday–Tuesday (2 days) = 3 working days total
```

**Interaction:**

- User edits Day Cost Rate input → value stored in `version.scheduleRules.dayCostRate`
- User toggles checkboxes → stored in `version.scheduleRules.bonusActive` and `.penaltyActive`
- "Save Rules" button triggers same version branching logic as other edits

---

## 8. CARD 6: Bug Severity Config + Collaboration Rating Catalog

**Purpose:** Display the read-only bug severity deduction table and the 5-tag collaboration rating scale.

**Layout:** Two sections within one card, separated by horizontal divider.

### Section 6A: Bug Severity Config

**Structure:**

```
[Card Header]
  • Title: "6. Bug Severity Config"
  • Badge: "Read-Only Standard" (gray pill with lock icon)

[Description]
  "Standard percentage deduction values per issue tracker severity status (Read-Only Enforced)"

[Table]
  Header: Severity Status | Deduction Percentage | Impact Scope Description
  Row 1: Critical | −50% | Escaped production crash / blocker
  Row 2: Major | −35% | Significant feature defect or regression
  Row 3: Minor | −20% | Non-blocking UI alignment or edge case
  Row 4: Feature | −5% | Valid scope addition / minor cosmetic
  Row 5: Info | 0% | Informational log or clarification
```

**Interaction:** None (read-only standard values, no edit buttons)

### Section 6B: Collaboration & Ownership Rating Catalog

**Structure:**

```
[Sub-Header]
  • Title: "6B. Collab & Ownership Rating Catalog (Standardized Scale)"
  • Badge: "Lead for Dev / Director for Lead"

[Description]
  "5 Standardized Rating Scale Tags submitted every 2 weeks (bi-weekly sprint cadence)
   by Team Lead (for Developers) or Engineering Director (for Team Leads):"

[Table]
  Header: Rating Tag Name | Score Percentage | Evaluator Guidance Criteria
  Row 1: Excellent | 100% | Outstanding ownership, mentoring & docs
  Row 2: Strong | 80% | Proactive communication & PR reviews
  Row 3: Satisfactory | 60% | Meets standard team expectations
  Row 4: Needs Improvement | 40% | Minimal engagement or delayed reviews
  Row 5: Unsatisfactory | 20% | Poor communication & lack of ownership
```

**Interaction:** None (read-only standard values)

---

## 9. Modals Used in Studio

### Modal: Add/Edit Dimension (`#modal-dimension`)

**Purpose:** Create a new dimension or edit an existing one.

**Form Fields:**

1. **Dimension Name:** Text input, required (e.g., "Delivery & Predictability")
2. **Short Key / Tag:** Text input, required (e.g., "Delivery")
3. **Benchmark Weight (%):** Number input, 0–100, required (e.g., 20)
4. **Attached Calculation Formula:** Dropdown select, required
   - Options: Schedule Day Cost Variance, Bug Severity Deductions, Pre-Release Defect Catch Rate, etc.
5. **Description & Data Source:** Textarea (e.g., "Work item timelines, estimated vs actual...")

**Automatic Versioning Note:**
At bottom of modal, a blue info panel:

- "Automatic Versioning: Saving modifications to an active or historical baseline will automatically branch a new Draft version, leaving existing versions intact."

**Footer Buttons:**

- Cancel (secondary)
- Save Dimension (primary)

**On Save Logic:**

```javascript
if (versionStatus === "active" || versionStatus === "historical") {
  // Auto-branch new Draft version
  const newVersion = branchNewDraftVersion(role, currentVersion);
  // Apply change to new Draft
  applyDimensionChange(newVersion, dimensionData);
  // Switch studio view to new Draft
  openVersionDetailStudio(roleKey, newVersion.versionId);
  showToast("success", "Version Branched", "Changes applied to new Draft v{id}");
} else {
  // Apply change in-place to existing Draft
  applyDimensionChange(currentVersion, dimensionData);
  showToast("success", "Dimension Updated", "Changes saved to Draft version");
}
```

### Modal: Create KPI Template (`#modal-create-kpi`)

**Purpose:** Create a new KPI template framework.

**Form Fields:**

1. **KPI Template Name:** Text input, required (e.g., "Mobile Engineering KPI")
2. **Description:** Text input (e.g., "Target role or team engineering metrics")

**Info Panel:**

- "Template Catalog Entry: This team template will be cataloged with its name and description pending dedicated KPI framework requirements."

**Footer Buttons:**

- Cancel (secondary)
- Save KPI Template (primary)

**On Save:**

- Creates a new role entry in `appState.roles` with `isConfigured: false` and empty `versions: []`
- Refreshes catalog view
- Shows toast: "KPI Template Created. Configure dimensions and create first version to activate."

### Modal: Add Task Weight Tag (`#modal-taskweight`)

**Purpose:** Create a new custom task weight tag.

**Form Fields:**

1. **Tag Name:** Text input, required (e.g., "Medium")
2. **Weight Percentage (%):** Number input, 1–100, required (e.g., 50)
3. **Scope & Criteria Description:** Text input, required (e.g., "Meaningful feature involving several components...")

**Footer Buttons:**

- Cancel (secondary)
- Save Weight Tag (primary)

**On Save:**

- Adds new entry to `appState.taskWeights` array
- Refreshes task weight table
- Shows toast: "Task Weight Tag Created"

---

## 10. Key UI Interaction Patterns Summary

### Accordion Expand/Collapse

- Click template header row → toggle chevron, insert/remove version sub-rows
- Only one template expanded at a time
- Version sub-rows are dynamically inserted into DOM

### View Transition (Catalog ↔ Studio)

- Click version sub-row → hide catalog (`display: none`), show studio (`display: block`)
- Click Back button → hide studio, show catalog
- No animation, instant transition

### Weight Status Bar Real-Time Update

- Every dimension weight change → recalculate sum → update status bar pill
- Valid (sum = 100): green pill "100% Valid ✓"
- Invalid (sum ≠ 100): red pill "Invalid (sum%)"

### Dimension Enable/Disable

- Disable → store `lastEnabledWeight`, set weight = 0, redistribute freed weight across remaining dims
- Enable → restore `lastEnabledWeight`, reduce other dims proportionally, rebalance to 100%

### Version Branching on Edit

- Edit any field in Active or Historical version → auto-branch new Draft
- Edit Draft version → apply in-place
- Show toast confirming branching or in-place save

### Enforce Version

- Button only visible if status = "draft" and sum = 100%
- Click → promote Draft to Active, demote current Active to Historical
- Update `enforcedDate` to today
- Show toast: "Version Enforced. Now active for all new tasks."

---

## 11. Empty States

**Catalog Table (No Templates):**

```
[Empty state row spanning all columns]
  Icon: inbox
  Text: "No KPI templates yet. Create one to get started."
```

**Version Sub-Rows (Template Has No Versions):**

- Template header row not expandable (chevron hidden or grayed)
- Clicking shows toast: "This framework is cataloged but not yet configured"

---

## 12. Toast Notification Patterns

**Position:** Fixed bottom-right of viewport

**Types:**

- `success` → green, checkmark icon (e.g., "Version Enforced", "Dimension Updated")
- `warning` → yellow, triangle icon (e.g., "Cannot disable last dimension", "Invalid weight sum")
- `info` → blue, info icon (e.g., "Unconfigured Template", "Feature not yet available")

**Duration:** Auto-dismiss after 3.5 seconds, click to dismiss immediately

**Examples:**

- "Version Branched: Changes applied to new Draft v2.1"
- "Dimension Disabled: Weights redistributed across remaining enabled dimensions"
- "Cannot Enforce Version: Total enabled weights must equal exactly 100%. Current: 95%"

---

This completes the Performance Config Studio UI structure guide. For detailed styling (colors, fonts, shadows), refer to `styles.css`. For layout logic and rendering, refer to `app.js` render functions (`renderKpiTemplatesListView()`, `openVersionDetailStudio()`, `renderCardDimensionList()`, etc.).
