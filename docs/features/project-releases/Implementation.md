# 🏗️ Implementation Architecture: Project Releases

## 1. System Architecture

```mermaid
graph TD
    Project["Project (project_id)"] --> ReleaseA["Release 1 (v1.0.0)"]
    Project --> ReleaseB["Release 2 (v2.0.0)"]

    ReleaseA --> Lead["Release Lead (User)"]
    ReleaseA --> Properties["Properties: Status, Tag, Labels, Target Date, Actual Date"]

    ReleaseA --> ScopeTab["Tab 1: Scope (Project Work Items)"]
    ScopeTab --> Progress["Live Progress Rollup (% Completed, Pending, Cancelled)"]

    ReleaseA --> OverviewTab["Tab 2: Overview (Description, Metrics)"]
    ReleaseA --> ChangelogTab["Tab 3: Changelog (Rich Text Editor)"]
```

---

## 2. Database Schema

### 2.1 Project Release Model (`db_table = "project_releases"`)

```python
class ProjectRelease(BaseModel):
    STATUS_CHOICES = [
        ("unreleased", "Unreleased"),
        ("released", "Released"),
        ("cancelled", "Cancelled"),
    ]

    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="project_releases")
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="project_releases")
    name = models.CharField(max_length=255)
    description_html = models.TextField(blank=True)
    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default="unreleased")
    tag = models.CharField(max_length=64, blank=True)
    target_date = models.DateField(null=True, blank=True)
    actual_date = models.DateField(null=True, blank=True)
    lead = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="lead_releases")
    changelog_html = models.TextField(blank=True)

    class Meta:
        db_table = "project_releases"
        unique_together = ["name", "project", "deleted_at"]
```

### 2.2 Project Release Issue Mapping (`db_table = "project_release_issues"`)

```python
class ProjectReleaseIssue(BaseModel):
    release = models.ForeignKey(ProjectRelease, on_delete=models.CASCADE, related_name="release_issues")
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="issue_releases")

    class Meta:
        db_table = "project_release_issues"
        unique_together = ["release", "issue"]
```

---

## 3. REST API Endpoints

| Method   | Endpoint                                                                        | Description                                          |
| :------- | :------------------------------------------------------------------------------ | :--------------------------------------------------- |
| `GET`    | `/api/workspaces/<slug>/projects/<project_id>/releases/`                        | List all Project Releases                            |
| `POST`   | `/api/workspaces/<slug>/projects/<project_id>/releases/`                        | Create a new Project Release                         |
| `GET`    | `/api/workspaces/<slug>/projects/<project_id>/releases/<id>/`                   | Retrieve release details and live progress counts    |
| `PATCH`  | `/api/workspaces/<slug>/projects/<project_id>/releases/<id>/`                   | Update status, dates, lead, or description           |
| `DELETE` | `/api/workspaces/<slug>/projects/<project_id>/releases/<id>/`                   | Soft delete release                                  |
| `GET`    | `/api/workspaces/<slug>/projects/<project_id>/releases/<id>/issues/`            | List work items in release scope                     |
| `POST`   | `/api/workspaces/<slug>/projects/<project_id>/releases/<id>/issues/`            | Attach work item to release (verifies project match) |
| `DELETE` | `/api/workspaces/<slug>/projects/<project_id>/releases/<id>/issues/<issue_id>/` | Remove work item from release scope                  |
| `PATCH`  | `/api/workspaces/<slug>/projects/<project_id>/releases/<id>/changelog/`         | Update changelog content                             |

---

## 4. Frontend Route & Component Mapping

```text
apps/web/app/(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/
├── releases/
│   ├── page.tsx                                      # Releases dashboard list (grouped by status)
│   └── [releaseId]/
│       ├── page.tsx                                  # Release Detail Dashboard
│       ├── overview/page.tsx                         # Overview tab (Progress, description, properties)
│       ├── scope/page.tsx                            # Scope tab (Work items table & add modal)
│       └── changelog/page.tsx                        # Changelog tab (Rich-text block editor)
```

---

## 5. Budget Execution Mode (`./docs/scripts/run.sh`)

- Executed using `./docs/scripts/run.sh` to ensure low system RAM consumption.
- Runs core PostgreSQL, Redis, RabbitMQ, and MinIO in Docker; Django backend and Web UI on host.
