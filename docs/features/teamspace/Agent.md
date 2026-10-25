# 🤖 Agent Guidelines & Operational Protocol: Teamspaces Development

## 1. Primary Directives

1. **Maintain Low RAM & Resource Efficiency**:
   - Always run local dev environment using `./docs/scripts/run.sh`.
   - Never spawn unnecessary heavy containers (`plane-pgadmin`, `plane-redisinsight`).
   - Scope monorepo builds using `pnpm --filter=web --filter=admin dev`.

2. **Non-Destructive Code & Data Operations**:
   - Never drop or destructive-reset PostgreSQL database tables.
   - Maintain strict backward compatibility for all existing REST API endpoints.
   - Keep baseline `main` branch clean; conduct development on scoped feature branches when working on new features.

3. **Strict Package Rebuilding Protocol**:
   - Whenever modifying `@plane/types` or `@plane/constants`, **always run**:
     ```bash
     pnpm --filter=@plane/types --filter=@plane/constants build
     ```
   - Rebuilding packages ensures that Vite / Next.js in `apps/web` picks up the latest compiled `dist` bundle without encountering 404 or missing import errors.

4. **Self-Contained Script Execution**:
   - Do not create arbitrary unneeded log files or directories in root or `scripts/`.
   - Cleanly handle process terminations using `./docs/scripts/stop.sh`.

---

## 2. Verification Protocol

Before declaring any feature complete:

- [ ] Ensure Django migrations compile cleanly (`python manage.py makemigrations` and `migrate`).
- [ ] Run `pnpm check` to verify TypeScript types and OxLint linting.
- [ ] Verify HTTP status codes (`HTTP 200 OK`) on port 8000 (Django API) and port 3000 (Web UI).
- [ ] Verify Teamspace Cycles metric calculation (e.g. 14 items assigned to team members out of 34 total project items).
- [ ] Verify Page Sharing access tiers (Private, Teamspace, Project, Specific User Invites by Email, Public Link).
- [ ] Test MinIO presigned URL uploads directly to `http://localhost:9000/uploads`.
- [ ] Confirm clean process shutdown via `./docs/scripts/stop.sh`.
