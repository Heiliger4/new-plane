# agent.md — Engineering KPI Framework

## Agent Implementation Instructions

This document is written for an autonomous coding agent. Read it fully before writing a single line of code. It tells you exactly what to build, in what order, and where each change lives.

---

## Your Mission

Implement the full Engineering KPI Performance Framework as described across the other docs in this folder. The codebase already exists — you are extending and correcting it, not building from scratch.

**Start by reading:**

1. `context.md` — understand the data model and file structure
2. `implementation.md` — understand all formulas and business logic
3. `PRD.md` — understand acceptance criteria
4. `ui.md` — understand layout and interaction patterns
5. `taskList.md` — follow the ordered task list

---

## Ground Rules

1. **Read before you write.** Always read the target file before editing it. Never assume what's there.
2. **Match the existing style.** This is vanilla JS. No frameworks, no imports, no build steps. Follow the patterns already in `app.js`.
3. **One change at a time.** Complete each task from `taskList.md` in order. Verify it works before moving to the next.
4. **No regressions.** Every change must keep existing features working. Run a full `renderAll()` mentally or literally after each change.
5. **Use the existing patterns.** Render functions write to the DOM directly. State mutations happen on `appState`. Modals use `.classList.add('active')` / `.classList.remove('active')`. Toasts use `showToast(type, title, message)`.
6. **Stay in the IIFE.** All `app.js` logic lives inside `(function() { ... })()`. Do not break that scope.

---

## Phase 0 — Prerequisites (Do These First, They Are Blocking)

### Task P0-1: Task Weight on Work Item Form

**What already exists:**

- `<select id="wi-weight-tag">` is already in `#modal-workitem` in `index.html`
- `updateSelectOptions()` already populates it from `appState.taskWeights`
- The workitem form handler already reads it: `taskWeightId: document.getElementById('wi-weight-tag').value`
- `calculateWorkItemPoints()` already uses `taskWeightId` to look up base points

**What to verify/fix:**

1. Open `index.html`, find `#modal-workitem` form body
2. Confirm `wi-weight-tag` select exists with `required` attribute and proper label "Task Weight (Difficulty) \*"
3. Confirm it is positioned in the form flow: Title → [Teamspace + Assignee row] → Task Weight → [Start Date + End Date row] → Completed Date
4. In `updateSelectOptions()` in `app.js`, confirm the option format is: `${tw.label} (${pct}%) — ${tw.desc.substring(0,40)}...`
5. In `renderWorkItems()`, confirm the "Task Weight Tag" column renders: `${tw ? tw.label : 'Standard'} (${twPct}%)`

If any of those are missing, add them. The field may already be fully functional — confirm before adding duplicate code.

---

### Task P0-2: Team Lead Rating Panel on Teamspace Cards

This is the main new feature. Follow these steps exactly.

**Step 1 — Add ratings to DEFAULT_STATE engineers**

In `app.js`, find `DEFAULT_STATE.engineers`. Add a `ratings` object to each engineer:

```javascript
// eng-1 Developer X
ratings: {
  collab:   { score: 80, lastRatedDate: "2026-10-01", ratedBy: "Alex Rivera" },
  quality:  { score: 80, lastRatedDate: "2026-10-01", ratedBy: "Alex Rivera" }
},

// eng-2 Developer Y
ratings: {
  collab:   { score: 80, lastRatedDate: "2026-10-01", ratedBy: "Alex Rivera" },
  quality:  { score: 80, lastRatedDate: "2026-10-01", ratedBy: "Alex Rivera" }
},

// eng-3 Sophia Chen (QA)
ratings: {
  collab:   { score: 80, lastRatedDate: "2026-10-01", ratedBy: "Sophia Chen" },
  quality:  { score: 80, lastRatedDate: "2026-10-01", ratedBy: "Sophia Chen" }
},

// eng-4 Marcus Vance (PO)
ratings: {
  collab:   { score: 80, lastRatedDate: "2026-10-01", ratedBy: "Marcus Vance" },
  quality:  { score: 80, lastRatedDate: "2026-10-01", ratedBy: "Marcus Vance" }
},

// eng-5 David Miller (DevOps)
ratings: {
  collab:   { score: 80, lastRatedDate: "2026-10-01", ratedBy: "David Miller" },
  quality:  { score: 80, lastRatedDate: "2026-10-01", ratedBy: "David Miller" }
}
```

**Step 2 — Build the rating panel HTML inside renderTeamspaces()**

In `app.js`, find `function renderTeamspaces()`. It builds `.team-card` elements. After the existing footer (Lead + Created date row), add a rating panel section.

The panel structure for each teamspace card:

```
[toggle button: "Rate Members ▼"]
[panel div: hidden by default, toggled by button]
  [header: "Team Lead Evaluations" | evaluator name badge]
  [for each engineer in this teamspace:]
    [engineer row]
      [avatar initials] [engineer name]
      [two columns:]
        [col 1: Collab & Ownership]
          label + "Every 2 Weeks" hint
          <select class="rating-collab-select" data-eng-id="{id}">
            Excellent — 100%
            Strong — 80%       ← pre-select current value
            Satisfactory — 60%
            Needs Improvement — 40%
            Unsatisfactory — 20%
          </select>
          "Last rated: {date}"
        [col 2: Engineering Quality]
          label + "Every 15 Days" hint
          <select class="rating-quality-select" data-eng-id="{id}">
            same 5 options, pre-select current
          </select>
          "Last rated: {date}"
  [Save Ratings button: data-teamspace-id="{id}"]
```

Build this as a string inside the `card.innerHTML` or append a separate element. Use `display: none` on the panel div initially.

**Step 3 — Wire the toggle button**

After `elements.teamspaceCardsContainer.appendChild(card)` in the loop, add:

```javascript
const toggleBtn = card.querySelector(".rate-members-toggle");
const panel = card.querySelector(".rating-panel");
if (toggleBtn && panel) {
  toggleBtn.addEventListener("click", () => {
    const isOpen = panel.style.display !== "none";
    panel.style.display = isOpen ? "none" : "block";
    toggleBtn.innerHTML = isOpen
      ? '<i class="fa-solid fa-users-gear"></i> Rate Members'
      : '<i class="fa-solid fa-chevron-up"></i> Close Ratings';
  });
}
```

**Step 4 — Wire the Save Ratings button**

Add a `saveTeamspaceRatings(teamspaceId)` function to `app.js`:

```javascript
function saveTeamspaceRatings(teamspaceId) {
  const ts = appState.teamspaces.find((t) => t.id === teamspaceId);
  const today = new Date().toISOString().split("T")[0];

  // Find all collab selects for this teamspace's engineers
  document.querySelectorAll(`.rating-collab-select[data-eng-id]`).forEach((sel) => {
    const engId = sel.dataset.engId;
    const eng = appState.engineers.find((e) => e.id === engId);
    if (!eng) return;
    // Only save for engineers in this teamspace
    if (eng.teamspaceId !== teamspaceId) return;

    if (!eng.ratings) eng.ratings = { collab: {}, quality: {} };
    eng.ratings.collab.score = Number(sel.value);
    eng.ratings.collab.lastRatedDate = today;
    eng.ratings.collab.ratedBy = ts ? ts.lead : "Team Lead";
  });

  document.querySelectorAll(`.rating-quality-select[data-eng-id]`).forEach((sel) => {
    const engId = sel.dataset.engId;
    const eng = appState.engineers.find((e) => e.id === engId);
    if (!eng) return;
    if (eng.teamspaceId !== teamspaceId) return;

    if (!eng.ratings) eng.ratings = { collab: {}, quality: {} };
    eng.ratings.quality.score = Number(sel.value);
    eng.ratings.quality.lastRatedDate = today;
    eng.ratings.quality.ratedBy = ts ? ts.lead : "Team Lead";
  });

  renderLeaderboard();
  showToast("success", "Ratings Saved", `Team evaluations updated for ${ts ? ts.name : teamspaceId}`);
}
```

Wire it by adding event delegation in the teamspace cards container after render:

```javascript
elements.teamspaceCardsContainer.querySelectorAll(".save-ratings-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    saveTeamspaceRatings(btn.dataset.teamspaceId);
  });
});
```

**Step 5 — Update calculateEngineerScores()**

Find `const dimQuality = ...` and `const dimCollab = ...` and replace:

```javascript
// BEFORE (wrong — uses bug formula):
const dimQuality = Math.max(0, 100 - qaBugsTotal * minorDeduction - prodBugsTotal * criticalDeduction);
const dimCollab = Math.round((dimDelivery + dimQuality) / 2);

// AFTER (correct — uses team lead ratings):
const dimQuality = engineer.ratings?.quality?.score ?? 80;
const dimCollab = engineer.ratings?.collab?.score ?? 60;
```

---

## Phase 1 — Fix Testing Score Formula

Find `const dimTesting = ...` in `calculateEngineerScores()` and replace:

```javascript
// BEFORE:
const dimTesting = Math.max(0, 100 - qaBugsTotal * 4);

// AFTER — bug severity deductions model:
let testingDeduction = 0;
const critDed = appState.bugSeverities.find((b) => b.severity === "Critical")?.deduction || 50;
const majDed = appState.bugSeverities.find((b) => b.severity === "Major")?.deduction || 35;
const minDed = appState.bugSeverities.find((b) => b.severity === "Minor")?.deduction || 20;
const featDed = appState.bugSeverities.find((b) => b.severity === "Feature")?.deduction || 5;

engWorkItems.forEach((wi) => {
  if (wi.qaEscapedBySeverity) {
    testingDeduction += (wi.qaEscapedBySeverity.critical || 0) * critDed;
    testingDeduction += (wi.qaEscapedBySeverity.major || 0) * majDed;
    testingDeduction += (wi.qaEscapedBySeverity.minor || 0) * minDed;
    testingDeduction += (wi.qaEscapedBySeverity.feature || 0) * featDed;
  } else {
    // Fallback: treat all prodBugs as Minor
    testingDeduction += Number(wi.prodBugs || 0) * minDed;
  }
});
const dimTesting = Math.max(0, 100 - testingDeduction);
```

---

## Phase 2 — Scorecard Modal Updates

In `openScorecardModal()`, find the 6-dimension table rows and update the Engineering Quality and Collaboration rows to show the team-lead rating source:

```javascript
// For Quality row — add last rated info:
`<td>Engineering Quality (Team Lead — Every 15 Days)</td>
 <td>${roleKPI.quality}%</td>
 <td>${metrics.dimScores.quality}%
   <div style="font-size:0.7rem;color:var(--text-muted);">
     Rated by ${engineer.ratings?.quality?.ratedBy || "Lead"} 
     on ${engineer.ratings?.quality?.lastRatedDate || "N/A"}
   </div>
 </td>
 <td>...</td>`
// For Collaboration row — same pattern:
`<td>Collaboration & Ownership (Team Lead — Every 2 Weeks)</td>`;
```

---

## Verification Checklist

After completing all phases, verify each item:

- [ ] Create a work item — confirm Task Weight dropdown appears, is required, saves correctly
- [ ] Work items table shows weight label and base points
- [ ] Open Fintech Core API teamspace card — "Rate Members" button visible
- [ ] Toggle opens panel with Developer X and Developer Y
- [ ] Both engineers show Collab and Quality dropdowns, both pre-selected at 80% (Strong)
- [ ] "Every 2 Weeks" hint on Collab, "Every 15 Days" hint on Quality
- [ ] Change Developer X Collab to Excellent (100%) → Save → Leaderboard score updates
- [ ] Scorecard for Developer X shows updated Collab score with rated-by info
- [ ] Engineering Quality and Collab scores in scorecard come from ratings, not bug formula
- [ ] Testing score uses bug severity deductions, not the old `qaBugsTotal * 4` formula
- [ ] Version branching still works: edit Active version → new Draft auto-created
- [ ] Reset Demo Data restores ratings to default 80%
- [ ] All toasts appear correctly for all actions
- [ ] No `alert()` calls remain (replace any found with `showToast()`)

---

## Do Not Touch

- `kpi_standalone_simulator.html` — do not break the existing simulator UI, it is already correct
- `DEFAULT_STATE.bugSeverities` — these are read-only standard values, never mutate them
- The `"Development"` role key delete protection — never remove this guard
- The weight normalization invariant — total enabled weights must always be 100
- KaTeX rendering — do not modify `renderAllKaTeXFormulas()`
- The accordion chevron animation and expand/collapse logic in `renderKpiTemplatesListView()`

---

## When Something Is Unclear

1. Re-read `context.md` for data model and function reference
2. Re-read `implementation.md` for formula details
3. Re-read `ui.md` for layout and interaction patterns
4. Check what the existing code already does before writing new code — many features are partially or fully implemented
5. When in doubt, match the pattern already used in the nearest similar function
