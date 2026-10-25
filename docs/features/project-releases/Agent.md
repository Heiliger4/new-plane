# 🤖 Agent Guidelines & Operational Protocol: Project Releases Development

## 1. Primary Directives

1. **Maintain Low RAM & Resource Efficiency**:
   - Always run local dev environment using `./docs/scripts/run.sh`.
   - Scope monorepo builds using `pnpm --filter=web --filter=admin dev`.

2. **Non-Destructive Code & Data Operations**:
   - Never drop or destructive-reset PostgreSQL database tables.
   - Maintain strict backward compatibility for all existing API endpoints.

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

- [ ] Run Django migrations cleanly (`python manage.py makemigrations` and `migrate`).
- [ ] Run `pnpm check` to verify TypeScript compilation and OxLint linting.
- [ ] Verify Project Release API endpoints (`/api/workspaces/<slug>/projects/<project_id>/releases/`).
- [ ] Verify project scope enforcement (attempting to attach a work item from another project returns `400 Bad Request`).
- [ ] Verify live progress bar updates upon changing work item states.
- [ ] Verify changelog rich-text auto-save functionality.
- [ ] Confirm clean process shutdown via `./docs/scripts/stop.sh`.
