# 🏗️ Implementation Architecture: Project-Scoped Teamspaces

## 1. System Architecture

```mermaid
graph TD
    Project["Project (project_id)"] --> TeamspaceA["Teamspace 1 (Frontend Team)"]
    Project --> TeamspaceB["Teamspace 2 (Backend Team)"]

    TeamspaceA --> LeadA["Team Lead (User)"]
    TeamspaceA --> MembersA["Team Members (User List)"]

    TeamspaceA --> WorkItemsA["Filtered Project Work Items (Assigned to Team Members)"]
    WorkItemsA --> Attributes["Work Item Details: Assignees, State, Priority, Due Date, Labels, Estimates"]

    TeamspaceA --> Widgets["Hosted Features: Overdue Banner, Progress Bar, Relations Graph, Treemap Stats, Info Panel"]
```

---

## 2. Database Schema

### 2.1 Project Team Model (`db_table = "project_teams"`)

```python
class ProjectTeam(BaseModel):
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="project_teams")
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="project_teams")
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    lead = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="lead_project_teams")
    logo_props = models.JSONField(default=dict)

    class Meta:
        db_table = "project_teams"
        unique_together = ["name", "project", "deleted_at"]
```

### 2.2 Project Team Member Model (`db_table = "project_team_members"`)

```python
class ProjectTeamMember(BaseModel):
    team = models.ForeignKey(ProjectTeam, on_delete=models.CASCADE, related_name="members")
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="project_team_memberships")

    class Meta:
        db_table = "project_team_members"
        unique_together = ["team", "member", "deleted_at"]
```

### 2.3 Project Team Page Model (`db_table = "project_team_pages"`)

```python
class ProjectTeamPage(BaseModel):
    ACCESS_LEVEL_CHOICES = [
        ("private", "Private"),
        ("teamspace", "Teamspace"),
        ("project", "Project"),
        ("specific_users", "Specific Users"),
        ("public", "Public Link"),
    ]

    team = models.ForeignKey(ProjectTeam, on_delete=models.CASCADE, related_name="pages")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="team_pages")
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="team_pages")
    name = models.CharField(max_length=255)
    description_html = models.TextField(blank=True)
    access_level = models.CharField(max_length=32, choices=ACCESS_LEVEL_CHOICES, default="teamspace")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="created_team_pages")
    secret_token = models.CharField(max_length=255, blank=True, null=True, unique=True)
    is_published = models.BooleanField(default=False)

    class Meta:
        db_table = "project_team_pages"
```

### 2.4 Project Team Page User Invite Model (`db_table = "project_team_page_members"`)

```python
class ProjectTeamPageMember(BaseModel):
    page = models.ForeignKey(ProjectTeamPage, on_delete=models.CASCADE, related_name="invited_users")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="shared_pages")

    class Meta:
        db_table = "project_team_page_members"
        unique_together = ["page", "user"]
```

---

## 3. REST API Endpoints

| Method   | Endpoint                                                                         | Description                                                                                                                            |
| :------- | :------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------- |
| `GET`    | `/api/workspaces/<slug>/projects/<project_id>/teams/`                            | List all Teamspaces for a Project                                                                                                      |
| `POST`   | `/api/workspaces/<slug>/projects/<project_id>/teams/`                            | Create a new Teamspace under Project                                                                                                   |
| `GET`    | `/api/workspaces/<slug>/projects/<project_id>/teams/<id>/`                       | Retrieve Project Teamspace details                                                                                                     |
| `PATCH`  | `/api/workspaces/<slug>/projects/<project_id>/teams/<id>/`                       | Update Teamspace Lead / Properties                                                                                                     |
| `DELETE` | `/api/workspaces/<slug>/projects/<project_id>/teams/<id>/`                       | Soft delete Teamspace                                                                                                                  |
| `GET`    | `/api/workspaces/<slug>/projects/<project_id>/teams/<id>/work-items/`            | List project work items assigned to team members with full metadata                                                                    |
| `GET`    | `/api/workspaces/<slug>/projects/<project_id>/teams/<id>/cycles/`                | List project cycles with team-scoped issue counts, progress %, and state distributions                                                 |
| `GET`    | `/api/workspaces/<slug>/projects/<project_id>/teams/<id>/cycles/<cycle_id>/`     | Get specific cycle metrics referencing ONLY work items assigned to team members (e.g. 14 team items instead of 34 total project items) |
| `GET`    | `/api/workspaces/<slug>/projects/<project_id>/teams/<id>/progress/`              | Team progress bar & overdue count                                                                                                      |
| `GET`    | `/api/workspaces/<slug>/projects/<project_id>/teams/<id>/relations/`             | Blocking / Blocked work item dependencies                                                                                              |
| `GET`    | `/api/workspaces/<slug>/projects/<project_id>/teams/<id>/pages/`                 | List Teamspace Pages (filtered by access level)                                                                                        |
| `POST`   | `/api/workspaces/<slug>/projects/<project_id>/teams/<id>/pages/`                 | Create Teamspace Page (defaults to `teamspace` scope)                                                                                  |
| `PATCH`  | `/api/workspaces/<slug>/projects/<project_id>/teams/<id>/pages/<page_id>/share/` | Update page sharing settings (Private, Teamspace, Project, Invites, Public Link)                                                       |
| `GET`    | `/api/workspaces/<slug>/projects/<project_id>/pages/`                            | List Project Pages (includes pages shared with `access_level='project'`)                                                               |

---

## 4. Frontend Route & Component Mapping

```text
apps/web/app/(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/
├── pages/
│   └── page.tsx                                      # Main Project Pages (Lists Project pages + Team pages shared to Project)
├── teamspaces/
│   ├── page.tsx                                      # List project teamspaces
│   └── [teamspaceId]/
│       ├── page.tsx                                  # Teamspace Dashboard (Work Items, Progress, Widgets)
│       ├── work-items/page.tsx                       # Full Work Items view
        ├── cycles/page.tsx                           # Team cycles roll-up
│       ├── views/page.tsx                            # Team views
│       └── pages/
│           ├── page.tsx                              # Dedicated Teamspace Pages list
│           ├── [pageId]/page.tsx                     # Team Page Editor & View
│           └── modal/share-modal.tsx                 # 5-tier Page Sharing & Permission Modal
```

---

## 5. Budget Execution Mode (`./docs/scripts/run.sh`)

- Executed using `./docs/scripts/run.sh` to ensure low RAM footprint.
- Runs core Postgres, Redis, RabbitMQ, and MinIO in Docker; Django API and Web UI on host.
