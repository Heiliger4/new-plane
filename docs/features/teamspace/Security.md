# 🔒 Security Architecture: Project-Scoped Teamspaces

## 1. Security Overview

Project-Scoped Teamspaces enforce strict multi-tenant and project-level data isolation. Each Teamspace is bound directly to a `project_id`, ensuring that work item queries, team memberships, and team views cannot leak data across project boundaries.

---

## 2. Authorization & Scoping Matrix

### 2.1 Role-Based Access Control

| Action                            | Workspace Admin | Project Admin | Project Member (In Team) | Project Member (Not in Team) | Guest |
| :-------------------------------- | :-------------: | :-----------: | :----------------------: | :--------------------------: | :---: |
| **Create Project Teamspace**      |       ✅        |      ✅       |            ❌            |              ❌              |  ❌   |
| **Delete Project Teamspace**      |       ✅        |      ✅       |            ❌            |              ❌              |  ❌   |
| **Edit Lead / Members**           |       ✅        |      ✅       |            ❌            |              ❌              |  ❌   |
| **View Teamspace Work Items**     |       ✅        |      ✅       |            ✅            |        ✅ (Read-only)        |  ❌   |
| **Comment on Teamspace**          |       ✅        |      ✅       |            ✅            |              ✅              |  ❌   |
| **Create Teamspace Page**         |       ✅        |      ✅       |            ✅            |              ❌              |  ❌   |
| **Share Page to Project**         |       ✅        |      ✅       |     ✅ (Author/Team)     |              ❌              |  ❌   |
| **Invite Specific User by Email** |       ✅        |      ✅       |     ✅ (Author/Team)     |              ❌              |  ❌   |
| **Publish Page (Public Link)**    |       ✅        |      ✅       |     ✅ (Author/Team)     |              ❌              |  ❌   |

---

## 3. Data Isolation & Work Item Scoping

1. **SQL Scoping Rule (Work Items & Teamspace Cycles)**:
   All database queries for Teamspace work items, states, and teamspace-scoped cycle progress enforce:

   ```sql
   SELECT * FROM issue
   WHERE project_id = :target_project_id
     AND cycle_id = :cycle_id -- (when viewing a specific cycle)
     AND id IN (
       SELECT issue_id FROM issue_assignee
       WHERE user_id IN (SELECT member_id FROM project_team_members WHERE team_id = :team_id)
     )
     AND deleted_at IS NULL
   ```

2. **SQL Scoping & Security Rules (Teamspace Pages)**:
   Page visibility check enforces:

   ```sql
   WHERE project_id = :target_project_id
     AND (
       (access_level = 'private' AND created_by_id = :user_id)
       OR (access_level = 'teamspace' AND team_id IN (SELECT team_id FROM project_team_members WHERE member_id = :user_id))
       OR (access_level = 'project')
       OR (access_level = 'specific_users' AND :user_id IN (SELECT user_id FROM page_user_memberships WHERE page_id = pages.id))
       OR (access_level = 'public' AND secret_token = :request_token)
     )
     AND deleted_at IS NULL
   ```

3. **Project Boundary Protection**:
   Attempting to access a Teamspace ID or Page ID via a URL belonging to a different `projectId` returns `HTTP 404 Not Found`.
4. **Guest Isolation**: Project Guests cannot be assigned as Teamspace Leads or members.
