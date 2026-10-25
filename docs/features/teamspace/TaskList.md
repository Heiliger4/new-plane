# 📋 TaskList: Project-Scoped Teamspaces Implementation

## Phase 1: Database Models & Backend API (`apps/api`)

- [ ] **1.1 Model Architecture (`apps/api/plane/db/models/project_team.py`)**
  - [ ] Implement `ProjectTeam` model (`project`, `name`, `description`, `lead`, `logo_props`).
  - [ ] Implement `ProjectTeamMember` model (`team`, `member`, `role`).
  - [ ] Implement `ProjectTeamPage` (`access_level`, `secret_token`, `is_published`) and `ProjectTeamPageMember` (user invites) models.
  - [ ] Implement `ProjectTeamView` models.
- [ ] **1.2 Migrations & ViewSets**
  - [ ] Run `python manage.py makemigrations` and `migrate`.
  - [ ] Implement REST ViewSet at `/api/workspaces/<slug>/projects/<project_id>/teams/`.
  - [ ] Implement Work Items filtering endpoint `/api/workspaces/<slug>/projects/<project_id>/teams/<team_id>/work-items/`.
  - [ ] Implement Teamspace Cycle filtering endpoint `/api/workspaces/<slug>/projects/<project_id>/teams/<team_id>/cycles/` (calculates cycle metrics referencing ONLY items assigned to team members).
  - [ ] Implement Page CRUD & Share ViewSet `/api/workspaces/<slug>/projects/<project_id>/teams/<team_id>/pages/`.
  - [ ] Update Project Pages ViewSet to display Teamspace Pages with `access_level='project'`.

## Phase 2: Monorepo Types & MobX Stores (`packages/` & `apps/web`)

- [ ] **2.1 Package Exports**
  - [ ] Define `IProjectTeam`, `IProjectTeamMember`, `IProjectTeamPage`, `TPageAccessLevel` in `@plane/types`.
  - [ ] Rebuild packages: `pnpm --filter=@plane/types --filter=@plane/constants build`.
- [ ] **2.2 MobX Store**
  - [ ] Create `ProjectTeamStore` in `apps/web/core/store/project-team.store.ts`.
  - [ ] Add `ProjectTeamPageStore` for managing team page state and sharing modal operations.
  - [ ] Add `ProjectTeamCycleStore` for managing teamspace-scoped cycle progress & metrics.

## Phase 3: Frontend UI Components (`apps/web`)

- [ ] **3.1 Project Navigation Integration**
  - [ ] Add **Teamspaces** tab under Project sidebar (`/projects/[projectId]/teamspaces`).
  - [ ] Build Teamspaces List view for Project (`/projects/[projectId]/teamspaces/page.tsx`).
- [ ] **3.2 Project Teamspace Detail Dashboard**
  - [ ] Build Teamspace Detail Page (`/projects/[projectId]/teamspaces/[teamspaceId]/page.tsx`).
  - [ ] Render Work Items table with Assignees, Priority, State, Due Date, Labels, Estimates.
  - [ ] Build Team Progress widgets (Overdue banner, Progress chart, Summary panel).
  - [ ] Build Team Relations graph (Blocking vs Blocked) & Treemap stats.
  - [ ] Build Right Info Panel (Properties, Members, Comments, Activity feed).
- [ ] **3.3 Teamspace Cycles & States Filtering**
  - [ ] Build Teamspace Cycles tab (`/projects/[projectId]/teamspaces/[teamspaceId]/cycles/page.tsx`).
  - [ ] Ensure cycle metrics, completion percentages, state distribution charts, and item lists reference ONLY items assigned to team members (e.g. 14 items out of 34 total project cycle items).
- [ ] **3.4 Teamspace Pages & Granular Sharing**
  - [ ] Build Teamspace Pages list view (`/projects/[projectId]/teamspaces/[teamspaceId]/pages/page.tsx`).
  - [ ] Build Page Share Modal (`Private`, `Teamspace`, `Project`, `Specific Users`, `Public Sharable Link`).
  - [ ] Build Specific User Invite selector (lookup workspace members by email).
  - [ ] Update Project Pages view (`/projects/[projectId]/pages`) to display team pages shared to Project.

## Phase 4: Verification

- [ ] Run `./docs/scripts/run.sh` and verify project-unique teamspaces in Web UI (`http://localhost:3000`).
- [ ] Verify Teamspace Cycles metric calculation (confirm 14 team items are referenced, not total 34 project cycle items).
- [ ] Verify 5-tier page sharing permissions (Private, Teamspace, Project, Specific User Email, Public Link).
