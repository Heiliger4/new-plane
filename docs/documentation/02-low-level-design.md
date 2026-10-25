# 2. Low-Level Design (LLD)

## 2.1 Module structure

### Repository

```
apps/
├── api/        Django backend (Python 3.12)
├── web/        main app (React Router 7 + Vite)
├── admin/      Super Admin
├── space/      public project pages
└── live/       real-time page editing (Node, Hocuspocus)
packages/       shared TypeScript: types, constants, ui, propel, editor, services, shared-state, hooks, i18n,
                utils, logger, decorators, tailwind-config, typescript-config, codemods
infrastructure/ docker (images, compose stacks, proxy), vault, jenkins, room for kubernetes/terraform/monitoring
security/       audits, scanner configuration (gitleaks, Trivy), guides, tools
docs/           product guide, feature specs, guides, Postman collection, scripts, this documentation
```

### Backend (`apps/api/plane`)

| Package           | Responsibility                                                                                                                                                                                                                                                                  |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `app/`            | The main API used by the web app: `views/`, `serializers/`, `urls/`, `permissions/` (role checks)                                                                                                                                                                               |
| `api/`            | The public REST API (`/api/v1/`) for API keys and integrations                                                                                                                                                                                                                  |
| `space/`          | Public endpoints for published projects (`/api/public/`): reading needs only the link; comments, reactions, votes and intake need sign-in                                                                                                                                       |
| `license/`        | The instance and Super Admin (`/api/instances/`): instance settings, instance admins, configuration                                                                                                                                                                             |
| `authentication/` | Sign-in, sign-up, password reset, OAuth (Google, GitHub, GitLab, Gitea), 2FA, session and security middleware                                                                                                                                                                   |
| `db/`             | Models, migrations (150+), encrypted fields (`fields.py`), management commands (seeds, Telegram, key rotation)                                                                                                                                                                  |
| `bgtasks/`        | Celery tasks: emails, notifications, exports, webhooks, KPI runs, activity log, clean-ups                                                                                                                                                                                       |
| `middleware/`     | Security headers, origin check, response encryption, activity log, request size limit, logging                                                                                                                                                                                  |
| `utils/`          | Domain logic shared by views and tasks: `kpi_framework/`, `estimate_scale.py`, `permissions/` (feature permission registry), `performance/`, `ceo_assistant/` (Griffin), `telegram/`, `crypto.py`, `totp.py`, `email_backend.py`, `executive_dashboard.py`, filters, paginators |
| `settings/`       | `common.py`, `local.py`, `production.py`, `test.py`                                                                                                                                                                                                                             |
| `tests/`          | `unit/`, `contract/app/`, `contract/api/`, `smoke/` (about 1,000 tests)                                                                                                                                                                                                         |

### Frontend (`apps/web`)

| Folder             | Responsibility                                                                                                       |
| ------------------ | -------------------------------------------------------------------------------------------------------------------- |
| `app/`             | Routes (React Router file routes), root layout, providers                                                            |
| `core/components/` | Screens and widgets by feature: issues, cycles, modules, pages, kpi, performance, estimates, teamspaces, settings... |
| `core/store/`      | MobX stores (one per domain: issues, cycles, projects, estimates, user, workspace...)                                |
| `core/services/`   | API clients (one per domain; e.g. `kpi-framework.service.ts`, `estimate-scale.service.ts`)                           |
| `core/hooks/`      | React hooks over stores and SWR (`use-estimate-scale.ts`, ...)                                                       |

`admin` and `space` follow the same layout. `live` has `controllers/` (health, collaboration), `extensions/`
(document loading and saving through the API) and `services/`.

## 2.2 Database schema

PostgreSQL holds about 130 models. The core relationships:

```mermaid
erDiagram
    USER ||--o{ WORKSPACE_MEMBER : "belongs to"
    WORKSPACE ||--o{ WORKSPACE_MEMBER : has
    WORKSPACE ||--o{ PROJECT : contains
    WORKSPACE ||--|| WORKSPACE_ESTIMATE_SCALE : "one scale"
    WORKSPACE ||--o{ GLOBAL_TEAM : "teamspaces"
    WORKSPACE ||--o{ WORKSPACE_ROLE : "custom roles"
    PROJECT ||--o{ PROJECT_MEMBER : has
    PROJECT ||--o{ STATE : defines
    PROJECT ||--o{ ISSUE : "work items"
    PROJECT ||--o{ CYCLE : sprints
    PROJECT ||--o{ MODULE : modules
    PROJECT ||--o{ PROJECT_TEAM : "project teamspaces"
    PROJECT ||--|| ESTIMATE : "copy of the scale"
    ESTIMATE ||--o{ ESTIMATE_POINT : "6 levels"
    ISSUE }o--|| STATE : "is in"
    ISSUE }o--o| ESTIMATE_POINT : "estimated at"
    ISSUE ||--o{ ISSUE_ASSIGNEE : "assigned to"
    ISSUE ||--o{ ISSUE_ACTIVITY : history
    CYCLE ||--o{ CYCLE_ISSUE : contains
    PROJECT_TEAM ||--o{ KPI_SCORE_SNAPSHOT : scored
    WORKSPACE ||--o{ WORKSPACE_ACTIVITY_LOG : audits
```

| Area                 | Main tables                                                                                                                                                                                                                                                                 |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| People and access    | `users`, `profiles`, `accounts` (OAuth tokens, encrypted), `sessions`, `user_two_factors`, `workspace_members` (role 20 Admin / 15 Member / 5 Guest, `require_two_factor`), `workspace_roles` (C-Suite, Director, custom roles with feature permissions), `project_members` |
| Work                 | `workspaces`, `projects`, `states`, `issues` and `issue_*` (assignees, labels, links, attachments, comments, relations, activities, versions), `cycles`, `modules`, `pages`, `views`, `intake*`, `project_releases*`                                                        |
| Estimates            | `workspace_estimate_scales` (the workspace's 6 named levels), `estimate_scale_points` (KPI points per level, dated), `estimates` / `estimate_points` (each project's read-only copy, `is_workspace_scale`)                                                                  |
| Teamspaces           | `global_teams`, `global_team_members`, `project_teams` (lead, director, KPI template, permission switches), `project_team_members`, teamspace pages, views and comments                                                                                                     |
| KPIs and performance | `kpi_template_versions` (versioned, weighted dimensions), `kpi_custom_templates`, `kpi_member_ratings`, `kpi_calculation_runs`, `kpi_score_snapshots`, time tracking, points ledgers                                                                                        |
| Assistant            | `assistant_conversations`, `assistant_messages`, `assistant_rules` (knowledge base)                                                                                                                                                                                         |
| Security and audit   | `workspace_activity_logs` (6 months), `user_audit_logs`, `response_encryption_keys` (encrypted), API tokens and logs                                                                                                                                                        |
| Integrations         | `telegram_connections`, webhooks and their logs, `instance_configurations` (Super Admin settings, secrets encrypted)                                                                                                                                                        |

The full schema is the models in `apps/api/plane/db/models/`; every change goes through a migration in
`apps/api/plane/db/migrations/`.

## 2.3 API endpoints

| Prefix                 | Who calls it                                                            | Authentication                                                                                                 |
| ---------------------- | ----------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `/auth/`               | Sign-in, sign-up, sign-out, magic code, password reset, OAuth callbacks | Session cookie (set here)                                                                                      |
| `/api/`                | The web app                                                             | Session cookie + CSRF + origin check                                                                           |
| `/api/instances/`      | Super Admin and the sign-in pages                                       | Admin session cookie (15 min); `GET /api/instances/` is public but returns only whether the instance is set up |
| `/api/v1/`             | Integrations and scripts                                                | `X-API-Key` header, rate-limited                                                                               |
| `/api/public/`         | Published project pages (space)                                         | None to read; sign-in to comment, react, vote or file a request                                                |
| `/live/` (live server) | The page editor                                                         | Session cookie, checked with the API                                                                           |

Main groups under `/api/workspaces/<slug>/` (the web app's API):

| Group                | Examples                                                                                                                                              |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| Projects             | `projects/`, `projects/<id>/members/`, `projects/<id>/states/`                                                                                        |
| Work items           | `projects/<id>/issues/`, `.../issues/<id>/` (PATCH), `.../issues/<id>/comments/`, `.../issues/<id>/history/`                                          |
| Sprints and modules  | `projects/<id>/cycles/`, `.../cycles/<id>/progress/`, `projects/<id>/modules/`                                                                        |
| Estimates            | `estimate-scale/` (GET everyone, PUT admins), `estimate-scale/points/` (POST/DELETE admins), `projects/<id>/estimates/` (read-only)                   |
| Teamspaces           | `global-teams/`, `projects/<id>/teams/`, `projects/<id>/teams/<id>/kpi/ratings/`                                                                      |
| KPIs                 | `kpi/templates/`, `kpi/calculation/`, `kpi/leaderboard/`, `kpi/members/<id>/scorecard/`                                                               |
| Dashboards and audit | executive dashboard (`dashboard/projects/`, `dashboard/teamspaces/`, `dashboard/people/`), `analytics/`, `activity-log/` (and `activity-log/export/`) |
| Roles                | `roles/`, `roles/members/<id>/` (custom roles and feature permissions)                                                                                |
| Assistant (Griffin)  | `assistant/ask/`, `assistant/conversations/`, `assistant/rules/` (knowledge base)                                                                     |
| Account              | `/api/users/me/`, two-factor (`/api/users/me/two-factor/`), response-encryption keys                                                                  |

Every endpoint, with examples, is in the Postman collection: `docs/api/postman/` (regenerate with
`python manage.py export_postman_collection`). The OpenAPI schema is served at `/api/schema/` (Swagger UI at `/api/schema/swagger-ui/`) when `ENABLE_DRF_SPECTACULAR` is on.

## 2.4 Request and data flow

A typical change, for example a scrum lead setting a work item's estimate:

1. The web app sends `PATCH /api/workspaces/<slug>/projects/<id>/issues/<id>/` with the session cookie.
2. Middleware, in order: CORS → security headers → **origin check** (cookie writes must come from the app's own
   origins) → gzip → static files → **session** (separate cookie for `/api/instances/`) → CSRF → authentication →
   **response encryption** (when asked for) → **forced password change** → **two-factor gate** → **activity log** →
   Super Admin audit → clickjacking → current user → **request size limit** → API and request logging.
3. The view checks the project role (`allow_permission`) and, for some features, a feature permission
   (`require_feature_permission`, from `utils/permissions/registry.py`).
4. The serializer validates the data, including domain rules (here: only admins and leads may set an estimate, and
   it locks once work starts, `utils/estimate_scale.check_estimate_point`).
5. The change is saved; activity is recorded; follow-up work (notifications, emails, webhooks, Telegram) is queued
   to RabbitMQ and done by the worker.
6. The web app's MobX store already shows the change (optimistic update) and reconciles with the response.

Other flows: pages edit through `live` (WebSocket, Y.js merges, saved via the API); files go straight to MinIO
through signed URLs; KPI scores are calculated nightly (and on demand) into `kpi_score_snapshots`, so past scores
never change.

## 2.5 Error handling

**Backend**

- Views extend `BaseViewSet` / `BaseAPIView`, whose `handle_exception` turns known errors into clean responses:
  validation errors and integrity errors → 400, missing objects → 404, unexpected errors → 500 (logged with the
  stack trace; the client never sees it).
- Permission failures → 403; not signed in → 401; rate limits → 429 (anonymous 30/minute, API keys per
  `API_KEY_RATE_LIMIT`, sign-in per `AUTHENTICATION_RATE_LIMIT`).
- Error bodies are `{"error": "<message for the person>"}` or field errors from the serializer.
- CSRF failures use a custom JSON view (`authentication/views/common.csrf_failure`).
- Background tasks catch and log their own errors (`utils/exception_logger.log_exception`); a failing email or
  webhook never breaks the request that queued it. Webhooks are retried and turned off after repeated failures, with
  an email to the owner.
- Values in encrypted columns that can't be decrypted raise `DecryptionError` rather than silently becoming empty.

**Frontend**

- Services unwrap API errors (`error.response.data`) and stores roll back optimistic changes when a call fails.
- Components show the server's message in a toast (`notifyError` in KPI settings, `setToast` elsewhere).
- A 401 sends the person to the sign-in page; a pending two-factor or password change sends them to that page.
