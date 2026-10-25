# 🔒 Security Architecture: Direct Admin User Account Creation & Mandatory Password Reset

## 1. Security Overview

Direct account creation by Admins introduces sensitive administrative operations and temporary credentials. The security architecture enforces strict Role-Based Access Control (RBAC), temporary JWT token scoping during password resets, robust password strength policies, and complete audit logging to prevent unauthorized access or token leakage.

---

## 2. Role-Based Access Control (RBAC) Matrix

| Action                             | Instance Admin (Super Admin) | Workspace Admin | Project Admin | Regular Member | Guest |
| :--------------------------------- | :--------------------------: | :-------------: | :-----------: | :------------: | :---: |
| **Create User Directly**           |              ✅              |       ✅        |      ❌       |       ❌       |  ❌   |
| **Force Password Reset on Member** |              ✅              |       ✅        |      ❌       |       ❌       |  ❌   |
| **Change Own Password**            |              ✅              |       ✅        |      ✅       |       ✅       |  ✅   |
| **Bypass Forced Password Reset**   |              ❌              |       ❌        |      ❌       |       ❌       |  ❌   |

---

## 3. Restricted Session & Token Isolation

When a user authenticates with `is_password_change_required = True`:

1. **Restricted Scope JWT**:
   - The authentication service issues a short-lived, restricted JWT containing `scope="password_change_only"`.
   - **Lifetime**: 15 minutes max expiration.
2. **Endpoint Restriction**:
   - The restricted token is rejected by all standard API middleware (Workspaces, Projects, Issues, Pages, Analytics, Settings) with `HTTP 403 Forbidden` (`code="FORCED_PASSWORD_CHANGE_REQUIRED"`).
   - The token is ONLY accepted at the dedicated endpoint:
     `POST /api/auth/complete-forced-password-change/`.
3. **Session Promotion**:
   - Only after successfully calling `POST /api/auth/complete-forced-password-change/` is a full session token (Access Token + Refresh Token + Session Cookie) issued.

---

## 4. Password Policy & Security Rules

- **Minimum Length**: 8 characters.
- **Complexity**: Must contain at least one uppercase letter, one lowercase letter, one numeric digit, and one special character (`!@#$%^&*`).
- **Temporary Password Re-use Prevention**: The new password CANNOT match the temporary/initial password set by the admin.
- **Brute Force Protection**: Failed attempts on `/force-password-change` trigger exponential backoff rate-limiting (max 5 attempts per minute).

---

## 5. Audit Logging

Every direct user account creation and forced password reset event logs an immutable record in `UserAuditLog`:

```python
class UserAuditLog(BaseModel):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    target_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="audit_logs")
    action = models.CharField(max_length=64) # e.g. "USER_DIRECT_CREATED", "PASSWORD_CHANGE_FORCED", "FORCED_PASSWORD_CHANGED"
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    metadata = models.JSONField(default=dict)
```
