# Execution Task List: Developer Performance & Time Tracking Module

## Phase 1: Minimal Database Models & Migrations (`apps/api`)

- [ ] **Task 1.1**: Define `StateTimerConfig` model with single-state enforcement in `apps/api/plane/db/models/state_timer.py`.
- [ ] **Task 1.2**: Define `IssueTimeTracking` and `IssueTimeTrackingLog` in `apps/api/plane/db/models/time_tracking.py`.
- [ ] **Task 1.3**: Define `KPIDefinition`, `KPIPerformanceLevel`, `KPIReward`, and `KPIEvaluation` in `apps/api/plane/db/models/kpi.py`.
- [ ] **Task 1.4**: Register new models in `apps/api/plane/db/models/__init__.py`.
- [ ] **Task 1.5**: Run `./apps/api/.venv/bin/python manage.py makemigrations` and `migrate` without modifying existing migrations.

---

## Phase 2: Signal Listeners & Evaluation Task (`apps/api`)

- [ ] **Task 2.1**: Implement non-blocking `post_save` listener in `apps/api/plane/bgtasks/time_tracking_signals.py` to handle `is_timer_start` -> `is_timer_stop` state transitions.
- [ ] **Task 2.2**: Implement Celery task `evaluate_issue_kpis` to process metrics (`Task Count`, `Task Time Efficiency`, `Low Bug Count`).

---

## Phase 3: REST API ViewSets & Permissions (`apps/api`)

- [ ] **Task 3.1**: Create `IsLeadOrAdminForTimeOverride` permission class.
- [ ] **Task 3.2**: Implement `StateTimerConfigViewSet` (with UI single-state toggle logic).
- [ ] **Task 3.3**: Implement `IssueTimeTrackingViewSet` (handling Lead manual overrides).
- [ ] **Task 3.4**: Implement `KPIDefinitionViewSet` for Admin/Owner settings.
- [ ] **Task 3.5**: Implement `DeveloperPointRuleViewSet` & `PointLedgerViewSet` for event-driven point allocation rules.
- [ ] **Task 3.6**: Implement `EmployeeOfTheMonthEndpoint` for Dashboard spotlight.

---

## Phase 4: Shared Workspace Types & MobX Stores (`packages/`)

- [ ] **Task 4.1**: Add TypeScript models to `packages/types/src/`.
- [ ] **Task 4.2**: Add Metric Constants (`TASK_COUNT`, `TASK_TIME_EFFICIENCY`, `LOW_BUG_COUNT`, `POINT_TRIGGERS`) in `packages/constants/src/`.
- [ ] **Task 4.3**: Create MobX stores in `packages/shared-state/src/`.
- [ ] **Task 4.4**: Compile workspace packages via `pnpm build`.

---

## Phase 5: Frontend UI Integration (`apps/web` & `apps/admin`)

- [ ] **Task 5.1**: Add `StateTimerConfigurator.tsx` to Project State Settings (disabling already-selected start/stop flags for other states).
- [ ] **Task 5.2**: Add `IssueTimeTrackingCard.tsx` to Issue side panel with Effective Time calculation and Lead override controls.
- [ ] **Task 5.3**: Render `EmployeeOfTheMonthMotionWidget.tsx` on Main Dashboard with configurable (>3) award pictures, smooth random motion animation, winner metrics, and dynamic leaderboard (Top 3/5/10).
- [ ] **Task 5.4**: Add Award Image uploader & display capacity configurator in Admin Settings (`apps/admin`).
- [ ] **Task 5.5**: Add Point Allocation Rule Configurator UI (`PointRuleConfigurator.tsx`) in Workspace Settings.
- [ ] **Task 5.6**: Implement open-ended KPI & Reward configurator UI in Admin Settings (`apps/admin`).

---

## Phase 6: Non-Breaking Verification & Testing

- [ ] **Task 6.1**: Run backend tests (`pnpm check` & `pytest`).
- [ ] **Task 6.2**: Verify single-state enforcement for `is_timer_start` and `is_timer_stop`.
- [ ] **Task 6.3**: Verify automatic timer accuracy and Lead override permissions.
- [ ] **Task 6.4**: Verify Employee of the Month motion carousel and active dynamic leaderboard animation.
- [ ] **Task 6.5**: Verify non-breaking baseline integrity across existing monorepo features.
