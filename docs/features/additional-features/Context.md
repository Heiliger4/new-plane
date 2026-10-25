# Codebase Context & Codebase Touchpoints Reference

## 1. Monorepo Structure & Core Stack (`v1.4.2`)

- **Root Directory**: `/home/penguin/Videos/work/plane-custom`
- **Base Tag**: `v1.4.2` (`makeplane/plane.git`)
- **Package Manager**: `pnpm` (`9.15.0`) with `workspace:*` internal linking.
- **Build System**: Turborepo (`2.9.18`) & `tsdown`.

---

## 2. Complete Codebase Touchpoints & Integration Map

This feature module touches 6 major systems across the Plane monorepo:

### ⚙️ Touchpoint 1: Configuration Part (State Settings & Admin Settings)

- **Project State Settings UI**:
  - File: `apps/web/app/components/project/settings/states/`
  - Function: Adds `is_timer_start` and `is_timer_stop` toggles to Project Workflow States. Enforces single-state selection per project (disabling flags on other states when set).
- **Project State Database Model**:
  - Files: [`apps/api/plane/db/models/state.py`](file:///home/penguin/Videos/work/plane-custom/apps/api/plane/db/models/state.py), [`apps/api/plane/db/models/state_timer.py`](file:///home/penguin/Videos/work/plane-custom/apps/api/plane/db/models/state_timer.py)
  - Function: Extends state metadata with `is_timer_start` and `is_timer_stop` booleans, enforcing single-state singleton validation in `save()`.
- **Admin KPI Configurator UI**:
  - File: `apps/admin/app/components/settings/kpi/`
  - Function: Admin UI for defining open-ended KPIs, formula rules, score ranges, and percentage salary increase rewards.

---

### 📊 Touchpoint 2: Dashboard Part (Widgets & Showcase)

- **Main Dashboard Layout**:
  - File: [`apps/web/app/components/dashboard/`](file:///home/penguin/Videos/work/plane-custom/apps/web/app/components/dashboard/)
  - Components:
    - `EmployeeOfTheMonthWidget.tsx`: Displays top developer banner based on monthly KPI evaluation scores.
    - `DeveloperKPIScorecard.tsx`: Renders developer velocity, task count, time efficiency, and quality scorecards.

---

### 🔒 Touchpoint 3: Permission & Access Control Part

- **Backend DRF Permission Class**:
  - File: `apps/api/plane/api/permissions/time_tracking.py`
  - Policy: Evaluates `ProjectMember.role` (Admin = 20, Lead = 15). Denies regular `Members` (role = 10) from applying manual time overrides or modifying state timer flags.
- **Frontend UI Action Guards**:
  - File: `apps/web/app/components/issues/issue-detail/`
  - Policy: Hides manual time entry fields and override buttons for non-lead users.

---

### 📝 Touchpoint 4: Issue Detail & Time Tracking Display Part

- **Issue Detail Sidebar Component**:
  - File: [`apps/web/app/components/issues/issue-detail/sidebar/`](file:///home/penguin/Videos/work/plane-custom/apps/web/app/components/issues/)
  - Component: `IssueTimeTrackingCard.tsx`
  - Function: Displays `Automatic Time`, `Manual Time`, and `Effective Time` with a "Lead Override Active" badge and Lead entry modal.

---

### ⚡ Touchpoint 5: State Transition Signals & Background Tasks Part

- **Django Signal Listener**:
  - File: `apps/api/plane/bgtasks/time_tracking_signals.py`
  - Function: Listens to Issue `post_save` signals. Starts timer when moving to state with `is_timer_start = True`; stops timer when moving to state with `is_timer_stop = True`.
- **Celery KPI Evaluation Worker**:
  - File: `apps/api/plane/bgtasks/kpi_evaluation_task.py`
  - Function: Computes `TASK_COUNT`, `TASK_TIME_EFFICIENCY`, and `LOW_BUG_COUNT` KPI scores upon issue completion.

---

### 📦 Touchpoint 6: Shared Types & Reactive State Part

- **TypeScript Interfaces**: `packages/types/src/time_tracking.ts`, `packages/types/src/kpi.ts`
- **Metric Constants**: `packages/constants/src/kpi.ts`
- **MobX Stores**: `packages/shared-state/src/stores/issue_time_tracking.store.ts`, `packages/shared-state/src/stores/kpi.store.ts`

---

## 3. Dependency Inventory

### System Dependencies

- **Node.js**: `v22.23.1` (Requires `>=22.18.0`)
- **Python**: `Python 3.12.3` (Virtualenv at `apps/api/.venv`)
- **PostgreSQL**: `PostgreSQL 15.7-alpine` (Port `5433`)
- **Redis**: `valkey:7.2.11-alpine` (Port `6379`)
- **RabbitMQ**: `rabbitmq:3.13.6-management-alpine` (Port `5672`)
- **MinIO**: `elestio/minio:latest` (Port `9000`)

---

## 4. Web Management Dashboards & Credentials

| Service            | Tool                    | URL                                                | Credentials / Connection Info                                                                                                                                                      |
| :----------------- | :---------------------- | :------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **PostgreSQL**     | **pgAdmin 4**           | [http://localhost:5050/](http://localhost:5050/)   | **Login Email**: `admin@plane.com`<br>**Login Password**: `plane`<br><br>**Host**: `plane-db`<br>**Port**: `5432`<br>**DB**: `plane`<br>**User**: `plane`<br>**Password**: `plane` |
| **Redis / Valkey** | **RedisInsight**        | [http://localhost:5540/](http://localhost:5540/)   | **Host**: `plane-redis`<br>**Port**: `6379`<br>**Name**: `plane-redis`                                                                                                             |
| **RabbitMQ**       | **RabbitMQ Management** | [http://localhost:15672/](http://localhost:15672/) | **User**: `plane`<br>**Password**: `plane`                                                                                                                                         |
| **MinIO S3**       | **MinIO Console**       | [http://localhost:9090/](http://localhost:9090/)   | **Access Key**: `access-key`<br>**Secret Key**: `secret-key`                                                                                                                       |
