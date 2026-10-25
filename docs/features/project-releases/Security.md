# 🔒 Security Architecture: Project Releases

## 1. Security Overview

Project Releases enforce strict project-level data isolation and multi-tenant security boundaries. Each Project Release is bound to a single `project_id`, ensuring that work item attachments, changelogs, tags, and progress calculations cannot leak data or accept items across project boundaries.

---

## 2. Authorization & Scoping Matrix

### 2.1 Role-Based Access Control (RBAC)

| Action                                | Workspace Admin | Project Admin | Project Member | Guest |
| :------------------------------------ | :-------------: | :-----------: | :------------: | :---: |
| **Enable/Disable Project Releases**   |       ✅        |      ✅       |       ❌       |  ❌   |
| **Create Project Release**            |       ✅        |      ✅       |       ✅       |  ❌   |
| **Edit Release Properties / Status**  |       ✅        |      ✅       |       ✅       |  ❌   |
| **Delete Project Release**            |       ✅        |      ✅       |       ❌       |  ❌   |
| **Add / Remove Scope (Work Items)**   |       ✅        |      ✅       |       ✅       |  ❌   |
| **Edit Release Changelog**            |       ✅        |      ✅       |       ✅       |  ❌   |
| **View Release Overview / Changelog** |       ✅        |      ✅       |       ✅       |  ✅   |

---

## 3. Data Isolation & SQL Scoping

1. **Strict Project Scope Enforcement**:
   When attempting to link a work item to a Project Release:

   ```python
   if issue.project_id != release.project_id:
       raise ValidationError("Work item must belong to the same project as the release.")
   ```

2. **SQL Scoping Rule**:
   All database queries for Project Releases and linked work items enforce:

   ```sql
   SELECT * FROM project_releases
   WHERE project_id = :target_project_id
     AND workspace_id = :target_workspace_id
     AND deleted_at IS NULL;
   ```

3. **URL Boundary Protection**:
   Attempting to view a release ID via a URL belonging to a different `projectId` returns `HTTP 404 Not Found`.

4. **Guest Isolation**: Project Guests have read-only access to published releases and cannot create, edit, or alter release scope.
