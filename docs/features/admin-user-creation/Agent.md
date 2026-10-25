# 🤖 Agent Guidelines & Operational Protocol: Direct Admin User Creation

## 1. Primary Directives

1. **Maintain Low RAM & Resource Efficiency**:
   - Always execute local dev environment using `./docs/scripts/run.sh`.
   - Scope monorepo builds using `pnpm --filter=web --filter=admin dev`.

2. **Non-Destructive Code & Data Operations**:
   - Never drop or destructive-reset PostgreSQL database tables.
   - Maintain strict backward compatibility for all existing authentication endpoints (`/api/auth/sign-in/`).

3. **Strict Package Rebuilding Protocol**:
   - Whenever modifying `@plane/types` or `@plane/constants`, **always run**:
     ```bash
     pnpm --filter=@plane/types --filter=@plane/constants build
     ```
   - Rebuilding packages ensures that Next.js / Vite in `apps/web` picks up compiled types without encountering missing import errors.

4. **Self-Contained Script Execution**:
   - Cleanly handle process terminations using `./docs/scripts/stop.sh`.

---

## 2. Verification Protocol

Before declaring feature implementation complete:

- [ ] Run Django migrations cleanly (`python manage.py makemigrations` & `migrate`).
- [ ] Run `pnpm check` to verify TypeScript compilation and OxLint linting.
- [ ] Verify Direct User Creation API endpoint `POST /api/workspaces/<slug>/members/create-user/`.
- [ ] Test login with newly created user and verify mandatory redirect to `/force-password-change`.
- [ ] Test password update and confirm successful workspace dashboard activation.
- [ ] Test Admin "Force Password Reset" action on an existing member.
- [ ] Confirm clean process shutdown via `./docs/scripts/stop.sh`.
