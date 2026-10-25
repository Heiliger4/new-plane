# 🚀 Product Requirements Document (PRD): Project-Scoped Teamspaces

## 1. Overview & Objectives

### 1.1 Executive Summary

In our customized architecture for `plane-custom`, **Teamspaces are strictly project-scoped** (`Project` $\rightarrow$ `Teamspace`). Unlike workspace-level teamspaces, each Project maintains its own unique set of Teamspaces (e.g., Project A can have _Frontend Teamspace_, _Backend Teamspace_; Project B can have _Mobile Teamspace_, _QA Teamspace_).

When a user opens a Project Teamspace, it displays the work items (issues) belonging to that project assigned to members of that specific teamspace, while retaining all rich hosted features (Overview metrics, progress widgets, team cycles, team views, team pages, relations graph, treemap stats, comments, and activity feeds).

### 1.2 Core Value Proposition

- **Project-Unique Scoping**: Every Teamspace belongs uniquely to a single Project.
- **Dedicated Team Members & Lead**: Each teamspace defines a Lead and a list of Team Members selected from project/workspace members.
- **Filtered Project Work Items**: Instantly displays all work items in the parent project assigned to teamspace members with full metadata (Assignees, Priority, State, Due Date, Labels, Estimates, Attachments).
- **Full Hosted Feature Parity**: Retains all features from Plane Hosted (Overdue banner, Progress charts, Relations dependency graphs, Treemap stats, Team Pages, Team Views, Comments, Activity feed).

---

## 2. Feature Specifications

### 2.1 Project-Level Hierarchy & Navigation

- **Location**: Located inside every Project under **Project Navigation $\rightarrow$ Teamspaces** (`/projects/[projectId]/teamspaces`).
- **Project Settings Toggle**: Managed per-project under **Project Settings $\rightarrow$ Features $\rightarrow$ Teamspaces**.

### 2.2 Teamspace Creation & Administration

- **Scope**: Scoped uniquely to `project_id`.
- **Fields**:
  - `Name` (Required, unique per project).
  - `Team Lead` (Dropdown of project members).
  - `Team Members` (Multi-select list of project members).
  - `Logo / Icon & Color` (Visual icon/avatar).
  - `Description` (Rich text overview).
- **Permissions**: Project Admin or Workspace Admin can create, edit, or delete Project Teamspaces.

### 2.3 Teamspace Dashboard & Tabs

#### Tab 1: Overview

- **Header**: Teamspace name, lead avatar, project breadcrumb, member count.
- **Work Items Table**: Full interactive list of work items in this project assigned to teamspace members, displaying Assignees, Priority, State, Due Date, Labels, Estimates.
- **Team Progress Widgets**: Overdue work items banner, progress bar chart (Due Date, Start Date, Priority), work item summary counts.
- **Team Relations Graph**: Blocking vs Blocked work item dependencies within the project team.
- **Team Treemap Stats**: Work item distribution grouped by Members or States.

#### Tab 2: Work Items

- Dedicated view of all project work items assigned to team members with Board (Kanban), List, Table, and Gantt layout switchers.

#### Tab 3: Cycles

- Aggregated roll-up of project cycles filtered **exclusively** by work items assigned to team members. Metrics, totals, completion percentages, and state distributions are calculated solely from the team's assigned items.

#### Tab 4: Views & Pages

- Team-level custom views and documentation pages scoped to this teamspace.

#### Tab 5: Info Panel (Right Sidebar)

- **Properties**: Team Lead, member count, work item counts.
- **Members**: List of team members with Lead badge and management actions.
- **Comments**: Team discussion thread.
- **Activity Feed**: Audit history of teamspace changes.

### 2.4 Teamspace Cycles & States Filtering & Metric Scoping

In a Project, cycles and state metrics span all project members. Inside a Teamspace, cycles and state views are **strictly team-scoped**:

1. **Cycle Metric Scoping**:
   - When a user views a Cycle inside a Teamspace (`/projects/[projectId]/teamspaces/[teamspaceId]/cycles/[cycleId]`), the cycle references **only work items assigned to members of that Teamspace**.
   - **Example Scenario**:
     - _Project Level_: Cycle 1 contains **34 total work items**.
     - _Teamspace Level_: Members of Teamspace A are assigned **14 work items** in Cycle 1.
     - _Teamspace Display_: Inside Teamspace A, Cycle 1 displays **14 items**. Total count, completed items, progress bar %, estimate points, and state breakdowns (Backlog, Unstarted, In Progress, Done, Cancelled) are computed **exclusively against those 14 items** (ignoring the remaining 20 items assigned to non-team members).
2. **State Distribution Scoping**:
   - State breakdown charts, Kanban columns, and state group summaries in the Teamspace Dashboard count items assigned strictly to team members.

### 2.5 Teamspace Pages & Granular Sharing Access Control

Every Teamspace includes a dedicated **Pages** workspace (`/projects/[projectId]/teamspaces/[teamspaceId]/pages`). Team members can create documents, meeting notes, specs, and wikis.

#### Page Sharing & Visibility Tiers

1. **Private (`private`)**: Visible exclusively to the page author/creator.
2. **Teamspace-Scoped (`teamspace`) [Default]**: Visible to all members belonging to this specific Teamspace. Remains hidden from other project members unless explicitly elevated.
3. **Project-Scoped (`project`)**: Shared with the entire project. Automatically appears in the main **Project Pages** list (`/projects/[projectId]/pages`), allowing any project member to read/edit based on project permissions.
4. **Specific Users / Private Invite (`specific_users`)**: Shared selectively with specific workspace users chosen by email or member selector from the company directory.
5. **Public Sharable Link (`public_link`)**: Generates a secure, public web URL allowing external/guest stakeholders to view the page without requiring a Plane account.

---

## 3. Success Criteria

1. **Project Scoping**: Teamspaces created in Project A are completely isolated from Project B.
2. **Work Item Precision**: Viewing a Teamspace accurately filters project work items by team member assignment.
3. **Teamspace Cycles & States Precision**: Teamspace Cycles display totals, state groups, and progress bars referencing ONLY work items assigned to team members (e.g., 14/14 team items instead of 34 total project items).
4. **Teamspace Pages & Granular Sharing**: Team pages stay team-scoped by default, populating to Project Pages when shared to project, supporting Private, Teamspace, Project, Specific User, and Public Link access levels.
5. **Full Parity**: All hosted features (overdue banners, relations graphs, treemaps, team docs) functioning inside local budget execution mode (`./docs/scripts/run.sh`).
