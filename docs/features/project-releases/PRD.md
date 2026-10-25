# 🚀 Product Requirements Document (PRD): Project Releases

## 1. Overview & Objectives

### 1.1 Executive Summary

In `plane-custom`, **Workspace-level Releases DO NOT exist**. All Releases are strictly **Project-Scoped** (`Project` $\rightarrow$ `ProjectRelease`). Each project manages its own independent releases, grouping work items (issues) from that project into named, versioned deliverables (e.g., `v1.0.0`, `v2.3.0-beta`).

Project Releases track delivery progress, manage release status (`unreleased`, `released`, `cancelled`), record target and actual release dates, designate a Release Lead, apply version tags and labels, and provide a dedicated rich-text **Changelog** for publishing release notes.

### 1.2 Key Architectural Principles

- **Project-Exclusive Scope**: Workspace-wide releases spanning multiple projects are completely removed. A release belongs uniquely to one project, and its scope can ONLY contain work items from that project.
- **No Global Sidebar Entry**: There is no workspace-level "Releases" menu in the sidebar. Releases are accessed exclusively within project navigation (`/projects/[projectId]/releases`).
- **Releases vs Cycles**:
  - **Cycles**: Time-boxed sprint containers (e.g., _Sprint 42: Oct 1 - Oct 14_) used for managing ongoing development velocity within a project.
  - **Releases**: Version-based deliverable containers (e.g., _Version 2.3.0_) for grouping, tracking, and communicating what is shipping, regardless of which cycle the work was completed in.

---

## 2. Feature Specifications

### 2.1 Project Settings & Toggle

- **Toggle Location**: **Project Settings $\rightarrow$ Features $\rightarrow$ Toggle Releases**.
- **Navigation Integration**: When enabled, a **Releases** tab appears in the project header navigation (`/projects/[projectId]/releases`).

### 2.2 Release Creation & Fields

- **Location**: Project Navigation $\rightarrow$ Releases $\rightarrow$ "Add Release" button.
- **Fields**:
  - `Name` (Required, unique within project, e.g., `v2.3.0 Release`).
  - `Description` (Rich text overview of release goals).
  - `Status` (Dropdown: `Unreleased` [Default], `Released`, `Cancelled`).
  - `Tag` (Version identifier string e.g., `v2.3.0`, `2024-Q4`).
  - `Labels` (Multi-select categorize chips e.g. `Mobile`, `UI/UX`, `Critical`).
  - `Target Date` (Planned shipping date picker).
  - `Actual Release Date` (Recorded when status changes to `Released`).
  - `Release Lead` (Single user picker from project members).

### 2.3 Release Detail Tabs

#### Tab 1: Overview

- **Header**: Release title, version tag, status badge, target date chip, lead avatar, actual release date.
- **Live Progress Tracker**:
  - Progress bar filling proportionally based on completed work items.
  - Counters: Completed work items (e.g., `18/22` - `82%`), Pending work items, Cancelled work items.
- **Description Editor**: Rich-text description of the release context and goals.

#### Tab 2: Scope

- **Work Items Table & Board**: Displays all project work items attached to this release.
- **Scope Restriction**: Only work items from the **current project** can be added.
- **Add / Remove Actions**: "Add work items" modal allows searching and linking project issues. Removing an issue unlinks it without deleting or modifying the issue.
- **Automatic Progress Calculation**: Issue state changes (Backlog $\rightarrow$ In Progress $\rightarrow$ Done) automatically update release progress counters in real time.

#### Tab 3: Changelog

- **Rich-Text Document**: Dedicated outward-facing release notes document.
- **Block Editor Support**: Full block editor supporting headers, bullet lists, code blocks, images, and callouts.
- **Auto-Saving**: Live auto-save as team members write release notes based on completed scope.

### 2.4 Work Item Detail & View Integration

- **Releases Property**: Every work item in a release-enabled project features a **Releases** property in its detail panel (alongside Cycle and Module).
- **Multi-Release Assignment**: Work items can be linked to one or more project releases (e.g., shipping a hotfix in both `v1.2.1` patch and `v2.0.0` major release).
- **Layout Display**: Releases column/indicator in List view, Table view, and Kanban cards.

---

## 3. Lifecycle & Status Workflow

```text
               ┌────────────────────────┐
               │  Unreleased (Default)  │
               │ (Work in progress)     │
               └───────────┬────────────┘
                           │
             ┌─────────────┴─────────────┐
             ▼                           ▼
  ┌──────────────────┐        ┌──────────────────┐
  │     Released     │        │    Cancelled     │
  │ (Actual date set)│        │ (Preserved history)│
  └──────────────────┘        └──────────────────┘
```

---

## 4. Success Criteria

1. **Strict Project Isolation**: Project Releases created in Project A are strictly isolated and contain only Project A work items.
2. **Accurate Progress Rollup**: Live progress bar dynamically calculates completion percentage based on linked issue state groups.
3. **Rich Changelog**: Dedicated rich-text changelog editor auto-saves release notes.
4. **Work Item Property**: Work items support inline release assignment across List, Table, and Kanban views.
5. **Budget Mode Compliance**: Works cleanly under `./docs/scripts/run.sh`.
