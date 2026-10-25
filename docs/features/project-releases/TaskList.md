# 📋 TaskList: Project Releases Implementation

## Phase 1: Database Models & Backend API (`apps/api`)

- [ ] **1.1 Database Models (`apps/api/plane/db/models/release.py`)**
  - [ ] Implement `ProjectRelease` model (`project`, `workspace`, `name`, `description`, `status`, `tag`, `target_date`, `actual_date`, `lead`, `changelog_html`).
  - [ ] Implement `ProjectReleaseIssue` mapping model (`release`, `issue`).
  - [ ] Implement `ProjectReleaseTag` and `ProjectReleaseLabel` models.
  - [ ] Run Django migrations (`python manage.py makemigrations` and `migrate`).
- [ ] **1.2 REST ViewSets & Endpoints**
  - [ ] Implement ViewSet at `/api/workspaces/<slug>/projects/<project_id>/releases/`.
  - [ ] Implement Scope ViewSet at `/api/workspaces/<slug>/projects/<project_id>/releases/<id>/issues/`.
  - [ ] Implement Changelog ViewSet at `/api/workspaces/<slug>/projects/<project_id>/releases/<id>/changelog/`.
  - [ ] Update Work Item ViewSet to serialize linked `releases` array.

## Phase 2: Monorepo Types & MobX Stores (`packages/` & `apps/web`)

- [ ] **2.1 Monorepo Types**
  - [ ] Define `IProjectRelease`, `IProjectReleaseIssue`, `TReleaseStatus` in `@plane/types`.
  - [ ] Rebuild monorepo packages: `pnpm --filter=@plane/types --filter=@plane/constants build`.
- [ ] **2.2 MobX Store**
  - [ ] Create `ProjectReleaseStore` in `apps/web/core/store/project-release.store.ts`.

## Phase 3: Frontend UI Components (`apps/web`)

- [ ] **3.1 Navigation & Feature Toggle**
  - [ ] Add **Releases** feature toggle in Project Settings (`/projects/[projectId]/settings/features`).
  - [ ] Add **Releases** tab to Project Navigation header (`/projects/[projectId]/releases`).
- [ ] **3.2 Releases Dashboard & Detail Views**
  - [ ] Build Releases List page (`/projects/[projectId]/releases/page.tsx`) grouped by status (`Unreleased`, `Released`, `Cancelled`).
  - [ ] Build Release Detail page (`/projects/[projectId]/releases/[releaseId]/page.tsx`) with Overview, Scope, and Changelog tabs.
  - [ ] Build Overview Tab progress widgets (bar chart, status chip, lead picker, date pickers).
  - [ ] Build Scope Tab with Add Work Items modal (project-scoped issue search).
  - [ ] Build Changelog Tab with rich-text editor and auto-save.
- [ ] **3.3 Work Item View Integration**
  - [ ] Add Releases property picker to Work Item detail panel sidebar.
  - [ ] Add Releases column/indicator to List, Table, and Kanban board views.

## Phase 4: Verification & Budget Execution

- [ ] Run `./docs/scripts/run.sh` and verify project release flows in Web UI (`http://localhost:3000`).
- [ ] Verify project scope enforcement (confirm issues from other projects are rejected).
- [ ] Verify live progress bar updates on issue state changes.
