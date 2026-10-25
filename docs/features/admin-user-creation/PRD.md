# 🚀 Product Requirements Document (PRD): Direct Admin User Account Creation & Mandatory Password Reset

## 1. Overview & Objectives

### 1.1 Executive Summary

In `plane-custom`, Workspace Admins and God-Mode Admins need the ability to directly provision user accounts without relying solely on email invitation flows. When an Admin creates a user account directly, the system generates the account with an initial/temporary password and marks the account as requiring a password change.

Upon the user's first login with their credentials, the system enforces a mandatory password reset (`is_password_change_required = True`), restricting access to all workspace data and project tools until a new permanent password is set.

### 1.2 Core Objectives

- **Direct User Account Provisioning**: Enable Admins to create new member accounts directly by providing Email, Full Name, Workspace Role, and an Initial/Temporary Password.
- **Mandatory First-Login Password Change**: Automatically lock the session on first login until the user successfully updates their password.
- **Admin Password Reset Enforcement**: Allow Admins to trigger "Force Password Change on Next Login" for any existing user at any time.
- **Seamless Authentication Flow**: Ensure the forced password change UI is smooth, intuitive, and secure.

---

## 2. Feature Specifications

### 2.1 Direct Account Creation Modal (Admin UI)

- **Location**: Workspace Settings $\rightarrow$ Members $\rightarrow$ "Add Member" dropdown $\rightarrow$ "Create Account Directly".
- **Fields**:
  - `Email Address` (Required, unique validation).
  - `First Name` & `Last Name` (Required).
  - `Workspace Role` (Admin, Member, Guest).
  - `Temporary Password` (Option to type manually or click "Auto-Generate").
  - `Send Welcome Email` (Checkbox toggle: sends email notification with login instructions).
- **Behavior**:
  - Instantly creates the user record in PostgreSQL.
  - Sets `is_password_change_required = True`.
  - Assigns the user to the target Workspace with the specified role.

### 2.2 First-Login Password Change Enforcement

- **Trigger**: When a user logs in via `/login` with credentials where `user.is_password_change_required == True`.
- **Response**: The API returns HTTP 200/202 with a restricted temporary token (`scope="password_change_only"`).
- **Web UI Behavior**:
  - The Next.js frontend intercepts the restricted token state and immediately redirects the user to `/force-password-change`.
  - Navigation bars, workspace sidebars, project boards, and API calls are blocked.
- **Form Requirements**:
  - `Current / Temporary Password`
  - `New Password`
  - `Confirm New Password`
  - Password strength meter (enforces minimum 8 chars, uppercase, lowercase, number, special char).
- **Completion**:
  - Upon submission, backend validates the new password, updates the hash, sets `is_password_change_required = False`, and revokes the temporary password.
  - Generates full session tokens and redirects the user to their workspace home page (`/[workspaceSlug]`).

### 2.3 Admin "Force Password Reset" Action

- **Location**: Workspace Members List $\rightarrow$ User Row Actions $\rightarrow$ "Force Password Change".
- **Functionality**:
  - Sets `user.is_password_change_required = True` on an existing user account.
  - Next time the user authenticates, they are prompted to change their password.

---

## 3. User Experience & Flow Diagram

```text
[ Admin Creates Account Directly ]
              │
              ▼
    User Account Created
(is_password_change_required = True)
              │
              ▼
[ User Logins at /login ]
              │
              ▼
   Auth System Validates Credentials
              │
  Is is_password_change_required == True?
         ├── YES ──► Redirect to /force-password-change
         │                 │
         │                 ▼
         │           User Enters New Password
         │                 │
         │                 ▼
         │           Password Updated
         │    (is_password_change_required = False)
         │                 │
         │                 ▼
         └── NO ───► Redirect to Workspace Dashboard
```

---

## 4. Success Criteria

1. **Direct Creation**: Admins can create accounts directly without requiring email link activation.
2. **Strict Enforcement**: Users with `is_password_change_required = True` cannot access any workspace data until their password is changed.
3. **Admin Controls**: Admins can trigger forced password resets on existing users.
4. **Budget Execution**: All flows work seamlessly under local budget execution (`./docs/scripts/run.sh`).
