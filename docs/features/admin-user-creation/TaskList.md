# 📋 TaskList: Direct Admin User Creation & Forced Password Reset

## Phase 1: Backend Django Models & Auth Endpoints (`apps/api`)

- [ ] **1.1 Database Schema (`apps/api/plane/db/models/user.py`)**
  - [ ] Add `is_password_change_required = models.BooleanField(default=False)` field to `User` model.
  - [ ] Create `UserAuditLog` model to track admin user creation and password resets.
  - [ ] Generate & apply Django migrations (`python manage.py makemigrations` & `migrate`).
- [ ] **1.2 REST ViewSets & Authentication Flow**
  - [ ] Update `SignInEndpoint` (`apps/api/plane/api/views/auth.py`) to inspect `user.is_password_change_required`.
  - [ ] Return restricted `password_change_only` JWT when `is_password_change_required == True`.
  - [ ] Create `DirectUserCreationViewSet` at `POST /api/workspaces/<slug>/members/create-user/`.
  - [ ] Create `CompleteForcedPasswordChangeViewSet` at `POST /api/auth/complete-forced-password-change/`.
  - [ ] Create `ForcePasswordResetViewSet` at `POST /api/workspaces/<slug>/members/<user_id>/force-password-reset/`.

## Phase 2: Monorepo Types & MobX Stores (`packages/` & `apps/web`)

- [ ] **2.1 Monorepo Types**
  - [ ] Define `IDirectUserCreatePayload`, `IForcedPasswordChangePayload`, `IForcedPasswordAuthResponse` in `@plane/types`.
  - [ ] Rebuild monorepo packages: `pnpm --filter=@plane/types --filter=@plane/constants build`.
- [ ] **2.2 MobX Store Updates**
  - [ ] Update `UserStore` (`apps/web/core/store/user.store.ts`) to manage `isPasswordChangeRequired` flag and restricted authentication states.

## Phase 3: Frontend UI Components & Middleware (`apps/web`)

- [ ] **3.1 Auth Guard Middleware**
  - [ ] Update Next.js auth middleware/guard to intercept `is_password_change_required` state.
  - [ ] Enforce automatic redirect to `/force-password-change`.
- [ ] **3.2 Force Password Change Screen**
  - [ ] Build `/force-password-change` page (`apps/web/app/(auth)/force-password-change/page.tsx`).
  - [ ] Include temporary password input, new password input, confirm password input, and real-time password strength indicator.
- [ ] **3.3 Admin Direct User Creation Modal**
  - [ ] Build "Create User Account Directly" modal in Workspace Members Settings (`apps/web/core/components/workspace/direct-create-user-modal.tsx`).
  - [ ] Include Email, Name, Role, Manual/Auto-generated Password, and Welcome Email toggle.
  - [ ] Add "Force Password Reset" option to Member row context menu.

## Phase 4: Verification & Budget Execution

- [ ] Run `./docs/scripts/run.sh` and verify complete flow.
- [ ] Test direct admin creation, first-login mandatory redirect to `/force-password-change`, password validation, and full workspace activation.
