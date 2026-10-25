# Product Requirements Document (PRD): Developer Performance, Time Tracking & Reward System

## 1. Executive Summary & Vision

The **Developer Performance & Time Tracking Module** introduces an automated, objective, and open-ended performance evaluation, time-tracking, and incentive engine for **Plane Custom**.

This system evaluates developers across three core productivity metrics:

1. **Task Count**: Rewarding developers who complete a high volume of tasks.
2. **Task Time Efficiency**: Rewarding developers who close tasks quickly relative to target durations.
3. **Issue Logged / Code Quality Metric**: Integrated with the issue tracker to reward developers who have minimal bugs or regression issues reported against their assigned work items.

All rewards (such as percentage-based salary increases, e.g., **"5% Salary Increase"**, custom perks, or recognition bonuses) and performance levels are **open-ended and fully configurable** by the Admin/Owner.

---

## 2. Core Functional Requirements

### 2.1. State-Configured Automatic Time Tracking Engine

The system automatically tracks active effort on work items based on Workflow State Flags configured per project:

- **State Configuration Flags**: Each Workflow State in a project includes two mutually exclusive configuration flags:
  - `is_timer_start` (Boolean): Flag designating the state that triggers the automatic timer.
  - `is_timer_stop` (Boolean): Flag designating the state that stops the automatic timer.
- **Strict Single-State Rule (Per Project)**:
  - **Only ONE state per project** can have `is_timer_start = True`. Enabling `is_timer_start` on a state automatically disables/unsets `is_timer_start` on all other states in the project.
  - **Only ONE state per project** can have `is_timer_stop = True`. Enabling `is_timer_stop` on a state automatically disables/unsets `is_timer_stop` on all other states in the project.

#### State Timer Lifecycle

```text
Issue Created ──→ [ Backlog ]
                     ↓ (State transition to state with is_timer_start = True)
                  [ In Progress ] ───→ Automatic Timer STARTS
                     ↓ (State transition to state with is_timer_stop = True)
                  [ Completed ] ────→ Automatic Timer STOPS (Saves automatic_duration_seconds)
```

---

### 2.2. Manual Time Tracking & Lead Override

- **Access Control**: ONLY **Project Leads**, **Team Leads**, and **Admins/Owners** can enter or edit manual time entries. Regular **Members** and **Guests** CANNOT modify or override time values.
- **Non-Destructive Override**: Manual time entries DO NOT delete or overwrite `automatic_duration_seconds`. Both values are stored independently.
- **Optionality**: Manual entries are optional. If unconfigured (`null`), the system defaults to the automatic time.

---

### 2.3. Effective Time Logic

All downstream reports, performance evaluations, and KPI calculations MUST use the **Effective Time**:

```text
                                    ┌───────────────────────┐
                                    │    Automatic Time     │
                                    └───────────┬───────────┘
                                                │
                                                ▼
                                   /─────────────────────────\
                                  <  Does Manual Time Exist?  >
                                   \─────────────────────────/
                                       │                 │
                                    No │                 │ Yes
                                       ▼                 ▼
                            ┌─────────────────────┐   ┌───────────────────┐
                            │ Effective Time =    │   │ Effective Time =  │
                            │ Automatic Time      │   │ Manual Time       │
                            └─────────────────────┘   └───────────────────┘
```

- **Scenario A (Automatic Only)**: Automatic = `10h 00m`, Manual = `Not Set` ➔ **Effective Time = 10h 00m**
- **Scenario B (Lead Override)**: Automatic = `12h 30m`, Manual = `7h 00m` (Lead Override) ➔ **Effective Time = 7h 00m**

---

### 2.4. Core Performance Metrics

The system measures developer performance across 3 configurable metric types:

1. **`TASK_COUNT` (Volume Metric)**: Total count of tasks completed within the measurement period. Developers completing a high volume of tasks receive higher score evaluations.
2. **`TASK_TIME_EFFICIENCY` (Speed Metric)**: Ratio of target time to effective time:
   $$\text{Efficiency Score} = \frac{\text{Target Time}}{\text{Effective Time}} \times 100$$
   Rewarding developers who close tasks quickly and efficiently.
3. **`LOW_BUG_COUNT` (Quality & Issue Tracker Integration)**: Tracks issues assigned to a developer in their task list and measures regression bugs or defect issues logged against their work. Developers with minimal issues logged under their name receive top quality ratings.

---

### 2.5. Open-Ended Performance Level Matrix

Performance levels are **NOT hard-coded** into fixed tiers. Admins/Owners can define an open-ended number of performance levels with custom names, score boundaries, and color identifiers.

#### Example Open-Ended Matrix

| Level Name                               | Score Range     | Description                                  |
| :--------------------------------------- | :-------------- | :------------------------------------------- |
| **Tier 1 - Developing**                  | $0\% - 85\%$    | Below baseline productivity threshold        |
| **Tier 2 - Meets Expectations**          | $86\% - 105\%$  | Consistently achieves target metrics         |
| **Tier 3 - High Performer**              | $106\% - 125\%$ | Exceeds volume and efficiency targets        |
| **Tier 4 - Exceptional (Top Performer)** | $> 125\%$       | Top developer performance across all metrics |

---

### 2.6. Configurable Reward Framework

Admins/Owners can associate configurable rewards with each performance level.

#### Configurable Reward Types

- **Percentage-based Salary Increase**: Configurable percentage (e.g. `5% Salary Increase`, `10% Salary Increase`).
- **Monetary / Points Allocation**: Customizable points or cash value balance.
- **Employee of the Month Spotlight**: Automated feature on the Main Dashboard banner.
- **Custom Description**: Any organization-defined perk or recognition.

---

### 2.7. Code Review Logging & Oversight (Leads & Directors)

- **Code Review Tracking**: Logs all code review activities completed by team members, team leads, and directors.
- **Review Metrics**: Measures review turnaround time, code review comments count, pull request approval rates, and quality score impact.
- **Leadership Visibility**: Team Leads and Directors have access to a centralized Code Review Log dashboard (`/projects/[projectId]/analytics/code-reviews`) to audit review velocity and quality checks.

---

### 2.8. Automated Underperformance Flagging & Early Intervention

- **Early Intervention Alerting**: When a developer's KPI score drops into **Tier 1 (Developing / Below Baseline Threshold)**, the system automatically creates an `UnderperformanceFlag`.
- **Automated Notifications**: Sends high-priority early intervention alerts to assigned Team Leads and Directors.
- **Intervention Tracking**: Logs recommended coaching actions, improvement targets, and follow-up review dates to help the developer recover before formal evaluation periods close.

---

### 2.9. Employee of the Month Spotlight & Dynamic Leaderboard Widget

The Main Dashboard (`/[workspaceSlug]`) features a dedicated, highly dynamic **Employee of the Month & Leaderboard Widget**:

#### Feature Specifications

1. **Configurable Award Image Gallery**:
   - Displays uploaded pictures of awards, trophies, and achievement badges stored in MinIO S3.
   - **Configurable Capacity**: Admins can configure the widget to display more than 3 award images (e.g., 3, 5, 10+ images).
2. **Randomized Motion Animation**:
   - Award images rotate and animate in a smooth, continuous, randomized motion pattern to create a captivating visual spotlight.
3. **Winner Metrics Display**:
   - Shows the Employee of the Month's avatar, name, role, total performance score, completed task count, time efficiency %, quality rating, and earned reward (e.g., _"5% Salary Increase"_).
4. **Active Dynamic Leaderboard**:
   - An interactive, real-time leaderboard ranking top developers for the active month (Top 3, Top 5, or Top 10).
   - Features animated ranking position shifts, Gold 🥇, Silver 🥈, Bronze 🥉 badges, and live metric scorecards.

---

### 2.10. Configurable Dynamic Point Allocation Rule Engine

Instead of static or hardcoded scores, the system features a **Rule-Based Dynamic Point Allocation Engine**. Admins/Owners can configure event-driven rules that dynamically award or deduct points based on developer actions:

#### Supported Configurable Point Triggers

1. **`TASK_COMPLETED_EARLY`**: Award $+X$ points (e.g. $+50$ pts) when a developer completes a task $\ge 20\%$ ahead of target duration.
2. **`HIGH_PRIORITY_TASK_CLOSED`**: Award $+X$ points (e.g. $+30$ pts) for closing `Urgent` or `High` priority work items.
3. **`ZERO_BUGS_IN_RELEASE`**: Award $+X$ points (e.g. $+100$ pts) when a project release version ships with 0 bugs logged against assigned items.
4. **`CODE_REVIEW_APPROVED`**: Award $+X$ points (e.g. $+15$ pts) for performing thorough code reviews on team items.
5. **`ON_TIME_DELIVERY_STREAK`**: Award $+X$ bonus points (e.g. $+75$ pts) for completing 5 or 10 consecutive tasks on/before target due date.
6. **`REGRESSION_BUG_LOGGED`** _(Penalty)_: Deduct $-Y$ points (e.g. $-20$ pts) when a regression defect is logged against completed work.

#### Admin Rule Configurator & Real-Time Ledger

- **Admin UI**: Managed in **Workspace Settings $\rightarrow$ Performance & Point Rules** (`/[workspaceSlug]/settings/kpis/point-rules`). Admins can toggle rules, edit point amounts, and set multipliers ($1.5\times$ for complex tasks).
- **Point Ledger**: Every point event creates an audit record in `DeveloperPointLedger`, which feeds dynamically into the **Active Dynamic Leaderboard**, **Employee of the Month Widget**, and **Salary Increase Tiers**.

---

### 2.11. Historical Evaluation & Auditability

- **Frozen Evaluations**: Each KPI evaluation generates an immutable `KPIEvaluation` snapshot storing the exact KPI configuration, effective time, score, performance level, and reward earned at evaluation time.
- **Configuration Safety**: Modifying a KPI definition or reward rule does NOT alter previously evaluated historical records.

---

## 3. Acceptance Criteria

### 3.1. State Configuration Flags & Single-State Rule

- [ ] Each State in Project Settings includes `is_timer_start` and `is_timer_stop` toggles.
- [ ] Enabling `is_timer_start` on a State automatically unsets `is_timer_start` on all other states in the same project.
- [ ] Enabling `is_timer_stop` on a State automatically unsets `is_timer_stop` on all other states in the same project.
- [ ] Moving an issue to the state with `is_timer_start = True` starts the timer.
- [ ] Moving an issue to the state with `is_timer_stop = True` stops the timer and calculates `automatic_duration_seconds`.

### 3.2. Manual Time Tracking & Lead Override

- [ ] Regular members CANNOT enter, edit, or clear manual time values.
- [ ] Project Leads, Team Leads, and Admins CAN enter and update `manual_duration_seconds`.
- [ ] Entering a manual time value updates `effective_duration_seconds` to `manual_duration_seconds` while leaving `automatic_duration_seconds` untouched.
- [ ] Issue Detail UI displays `Automatic Time`, `Manual Time`, and `Effective Time` with a clear badge when a Lead Override is active.

### 3.3. Configurable KPI, Code Review & Reward System

- [ ] Admins/Owners can configure dynamic KPIs in Settings for `TASK_COUNT`, `TASK_TIME_EFFICIENCY`, and `LOW_BUG_COUNT`.
- [ ] Admins/Owners can configure event-driven Point Allocation Rules (early task completion, urgent issue resolution, zero-bug releases, code reviews, streaks, and regression penalties).
- [ ] Code Review Logs are captured and tied to Team Leads and Directors.
- [ ] Automated underperformance flags trigger early intervention alerts to Leads/Directors when a developer drops below baseline threshold.
- [ ] Admins/Owners can create open-ended Performance Levels with customizable names and score thresholds.
- [ ] Admins/Owners can configure percentage-based salary increases (e.g., `5% Salary Increase`), points, and badges per level.
- [ ] Main Dashboard renders the Employee of the Month widget with configurable (>3) award pictures, random motion animation, top metrics, and active dynamic leaderboard.
- [ ] Evaluation snapshots store immutable JSON data; editing a KPI configuration does not alter past evaluation records.
