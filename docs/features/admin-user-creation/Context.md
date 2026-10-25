# 🧠 Context Architecture: Direct Admin User Creation & Forced Password Reset

## 1. Context Overview

This document provides system context for **Direct Admin User Account Creation & Mandatory First-Login Password Reset** in `plane-custom`.

Rather than sending email invite links that require user self-registration, Workspace Admins and Super Admins can directly provision user accounts in PostgreSQL with a temporary password. The authentication system detects `user.is_password_change_required == True` during login, issuing a restricted JWT and enforcing immediate redirection to `/force-password-change`.

---

## 2. Monorepo Route & Component Mapping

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

## 3. Active System Services & Endpoints

- 🌐 **Plane Web UI**: [http://localhost:3000](http://localhost:3000)
- 🐍 **Django API Backend**: [http://localhost:8000/api/](http://localhost:8000/api/)
- 👑 **Super Admin**: [http://localhost:3001/super-admin](http://localhost:3001/super-admin)
- 🪣 **MinIO S3**: [http://localhost:9000](http://localhost:9000)
- 🐰 **RabbitMQ**: [http://localhost:15672](http://localhost:15672)
- 🐘 **PostgreSQL DB**: `localhost:5433` (Database: `plane`)
