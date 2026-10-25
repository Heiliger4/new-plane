# 🏗️ Implementation Architecture: Direct Admin User Creation & Forced Password Reset

## 1. System Architecture & Auth Flow

```mermaid
sequenceDiagram
    autonumber
    actor Admin
    actor User
    participant AdminUI as Web UI (Admin)
    participant AuthUI as Web UI (User Auth)
    participant API as Django REST API
    participant DB as PostgreSQL DB

    Admin->>AdminUI: Fills Direct User Creation Form (Email, Role, Temp Password)
    AdminUI->>API: POST /api/workspaces/<slug>/members/create-user/
    API->>DB: Creates User (is_password_change_required=True, password_hash)
    API-->>AdminUI: HTTP 201 Created (User Account Provisioned)

    User->>AuthUI: Enters Email & Temp Password on /login
    AuthUI->>API: POST /api/auth/sign-in/
    API->>DB: Validates Password & Checks is_password_change_required
    DB-->>API: returns is_password_change_required = True
    API-->>AuthUI: HTTP 200 OK (restricted_token, is_password_change_required=True)
    AuthUI->>AuthUI: Redirects to /force-password-change (Blocks dashboard access)

    User->>AuthUI: Submits New Password
    AuthUI->>API: POST /api/auth/complete-forced-password-change/ (Bearer restricted_token)
    API->>DB: Updates password_hash, sets is_password_change_required=False
    API-->>AuthUI: HTTP 200 OK (Full Access & Refresh Tokens)
    AuthUI->>AuthUI: Redirects to Workspace Home (/[workspaceSlug])
```

---

## 2. Database Schema

### 2.1 User Model Extension (`apps/api/plane/db/models/user.py`)

```python
class User(AbstractBaseUser, PermissionsMixin, BaseModel):
    # Existing fields...
    email = models.EmailField(unique=True, max_length=255)
    first_name = models.CharField(max_length=255, blank=True)
    last_name = models.CharField(max_length=255, blank=True)

    # NEW FIELD
    is_password_change_required = models.BooleanField(
        default=False,
        help_text="Designates whether the user is required to change their password on next login."
    )
```

### 2.2 Audit Log Model (`apps/api/plane/db/models/audit.py`)

```python
class UserAuditLog(BaseModel):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="actions_performed")
    target_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="audit_events")
    action = models.CharField(max_length=64)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    metadata = models.JSONField(default=dict)

    class Meta:
        db_table = "user_audit_logs"
```

---

## 3. REST API Endpoint Specifications

| Method | Endpoint                                                         | Description                                                     | Auth Required |                   Scope                   |
| :----- | :--------------------------------------------------------------- | :-------------------------------------------------------------- | :-----------: | :---------------------------------------: |
| `POST` | `/api/workspaces/<slug>/members/create-user/`                    | Direct creation of user account with temp password              |      Yes      |              Workspace Admin              |
| `POST` | `/api/auth/sign-in/`                                             | Standard Login endpoint (returns `is_password_change_required`) |      No       |                  Public                   |
| `POST` | `/api/auth/complete-forced-password-change/`                     | Submit new password to fulfill forced reset requirement         |      Yes      | Restricted Token (`password_change_only`) |
| `POST` | `/api/workspaces/<slug>/members/<user_id>/force-password-reset/` | Admin trigger to force password change on next login            |      Yes      |              Workspace Admin              |

---

## 4. Frontend Route & Component Mapping

```text
apps/web/
├── app/
│   ├── (auth)/
│   │   ├── login/page.tsx                            # Login form (detects forced password reset state)
│   │   └── force-password-change/
│   │       └── page.tsx                              # Dedicated forced password reset screen
│   └── (all)/[workspaceSlug]/(settings)/settings/(workspace)/members/
│       └── page.tsx                                  # Workspace members management page
├── core/
│   └── components/
│       └── workspace/
│           ├── direct-create-user-modal.tsx          # Admin direct account creation modal
│           └── force-password-reset-confirm-modal.tsx# Admin confirmation modal to force password change
```

---

## 5. Local Budget Execution (`./docs/scripts/run.sh`)

- Executed using `./docs/scripts/run.sh` to maintain low system memory utilization.
- PostgreSQL, Redis, RabbitMQ, and MinIO run in Docker; Django backend and Web UI run on host.
