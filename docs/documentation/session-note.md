# Session note: continuing the test-coverage work

Paste the prompt below into a new Claude Code session (any account) opened in this repository's folder
(`/home/penguin/Videos/work/plane-custom`). It has everything the work so far depends on. Update the **Current state**
part when you stop, so the next session starts from the right place.

---

## Prompt

You are continuing work on Eaglelion, a customised Plane (project management) app: Django API in `apps/api`, React
Router web apps in `apps/web`, `apps/admin`, `apps/space`, shared packages in `packages/`. Read `AGENTS.md` and
`docs/documentation/` (start with `04-testing.md`, `05-security.md` and `06-changelog-and-decisions.md`) before
changing anything.

### What we're doing

Raising backend test coverage step by step toward **93–95 %** (not 100: see "Don't test" below), and fixing every real
bug or security hole the tests find. Order agreed with the owner:

1. **Easy ones first:** delete the dead code listed below (the owner approved), then the small areas: operator
   commands (seeding), database model helpers, Super Admin workspace screens, the activity-log middleware, public pages
   (intake, board grouping, file links).
2. **Critical ones next:** sign-in (email/password screens on public pages, sign-out, sessions, rate limits),
   permission helpers, the public API `/api/v1/` (work items, files, sprints, invitations, members, stickies), file
   uploads/downloads and work item attachments, input validation in serializers.
3. **Then the rest:** remaining app screens (profile/account, workspace and user pages, saved views, teamspace
   comments/views/pages), helpers (filter engine, paginator, KPI framework versions/providers, the Griffin assistant),
   background jobs (link previews with mocked fetches, invitation/email jobs, version backfills, file copies).

After each batch: run the full suite with coverage, then raise the floor in `infrastructure/jenkins/Jenkinsfile`
(`--cov-fail-under=N`, N = the measured coverage rounded down). Never lower it. Update `docs/documentation/04-testing.md`
(coverage table and "what the remaining … is") and `06-changelog-and-decisions.md` (fixes found).

### Dead code to delete (approved)

- `apps/api/plane/utils/permissions/page.py`: an old copy of the page permission; the app uses
  `plane/app/permissions/page.py`. Check `plane/utils/permissions/__init__.py` and imports first.
- `apps/api/plane/utils/exporters/`: Plane's alternative exporter, unused (the app exports with `plane/utils/porters`).
  `plane/tests/unit/utils/test_xlsx_export_sanitization.py` and `plane/tests/unit/bg_tasks/test_export_jobs.py` import
  it; move those checks to the porters formatters.
- `issue_task` in `apps/api/plane/bgtasks/issue_version_sync.py` and `IssueVersion.log_issue_version` (never called).
- Always `git grep` for every name before deleting; delete nothing else without asking.

### Don't test (and don't hide)

- Defensive branches that only run on outages (lost database or network connection) and code for cloud services we
  don't run. Don't fake outages everywhere to reach them.
- Never add `# pragma: no cover`, never disable a scanner, never deselect or weaken a test to pass. A test must fail
  without the change it covers (check it once against the old code).
- The demo-data generator (`create_dummy_data`, `bgtasks/dummy_data_task.py`) and `export_postman_collection` stay
  for now (tested already); they are to be removed before going live (noted in `04-testing.md`).

### Rules the owner set (always apply)

- Security first: it's enterprise software. Don't break any security procedure, never print or log secret values,
  never send secrets in request headers, never suppress findings to pass. Don't break other functionality.
- Settings and secrets live only in **Vault** (no `.env` files). Run things with
  `infrastructure/vault/scripts/vault-run.py <component> -- <command>`. If Vault is sealed after a restart:
  `python3 infrastructure/vault/scripts/start.py`.
- **Git workflow:** the main folder stays on branch `ngrok-tunnel` (the running dev stack serves it; never switch
  branches there and never commit tunnel-only changes to `main`). For each piece of work: create a worktree in your
  scratchpad (`git worktree add -b <type>/<name> <scratchpad>/wt main`), commit there, merge into `main`
  (`--no-ff`), then in the main folder `git merge main` into `ngrok-tunnel`, push both, remove the worktree and the
  branch. Run gitleaks by hand before merging:
  `docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:v8.24.3 git /repo --config /repo/security/config/gitleaks.toml --log-opts="main..<branch>" --redact --no-banner`
  (run from the main folder; a worktree's history isn't visible from inside it).
- Lint before committing: `apps/api/.venv/bin/ruff format <changed files>` and `ruff check` (only the files you
  changed; don't reformat others). Frontend: `node_modules/.bin/oxfmt` and `oxlint` on changed files, then
  `pnpm turbo run build --filter="./packages/*"` and `cd apps/web && pnpm run check:types`. In a worktree, link
  `node_modules` from the main folder first (workspace `@plane/*` packages must point at the worktree's `packages/`).
- New UI text needs every locale: follow the `translate` skill (`.claude/skills/translate`), then
  `cd packages/i18n && pnpm run sync:check`.
- Commit messages end with a `Co-Authored-By:` line for the model you are.

### Running the backend tests (Docker, isolated test stack)

From the main folder (mount the worktree's code with `-v`):

```bash
export EAGLELION_API_ENV_FILE=$PWD/apps/api/.env.example HOST_UID=$(id -u)
docker compose -f infrastructure/docker/compose/test.yml up -d test-db test-redis test-mq
WT=<your worktree>
docker compose -f infrastructure/docker/compose/test.yml run --no-deps --rm \
  -v "$WT/apps/api/plane:/code/plane" -v "$WT/apps/api/templates:/code/templates" api-tests \
  pytest -q -p no:cacheprovider --tb=short <test files>
```

- Always `--no-deps` (the test MinIO never becomes healthy; the tests don't use it).
- Full run with coverage (~14 minutes; run it in the background): add `--create-db --deselect
plane/tests/contract/app/test_postman_collection_app.py --cov=plane --cov-report=json:/cov/coverage.json` and mount
  a folder at `/cov` with `-e COVERAGE_FILE=/tmp/.coverage`. Never run two test containers at once (they share the test
  database).
- Celery tasks aren't eager in tests: call task functions directly, or mock `.delay`. Email goes to `mail.outbox`.
  The test stack has no outside DNS (mock URL checks such as the webhook `validate_url`). Clear the cache in tests that
  hit rate limits.
- Tear down afterwards: `docker compose -f infrastructure/docker/compose/test.yml down -v`.
- Look at existing tests in `apps/api/plane/tests/` for patterns: `contract/app/test_every_route_outsider_app.py`
  (route-wide permission sweep), `unit/test_operator_commands.py`, `contract/app/test_pages_app.py`.

### Dev stack

`./docs/scripts/run.sh` in a terminal (web :3000, admin :3001, API :8000). After backend or package changes,
stop the old processes (runserver, celery worker, react-router dev) and start `run.sh` again. `run.sh` doesn't
migrate: after new migrations run
`(cd apps/api && python3 ../../infrastructure/vault/scripts/vault-run.py api -- .venv/bin/python manage.py migrate)`
(back up the affected tables first if it's a data migration). Don't run Jenkins while the dev stack is up (memory).

### Current state (update this when you stop)

- Date: 2026-10-21. Branch `main` is up to date and pushed; `ngrok-tunnel` has `main` merged.
- Coverage **94.1 %** (29,904 of 31,794 lines; 1,997 tests passing); Jenkins floor **94 %**. The 93–95 % goal is
  met; steps 1–3 are done.
- What's left is mostly defensive code and code that can't run (`04-testing.md` §4.5 lists both). About 95 % is the
  realistic ceiling. Remaining reachable bits: less-used branches of app views, public API serializers, `seed_eaglelion`.
- Decided: the unreachable code in `04-testing.md` §4.5 and the dev-only tools stay. The owner said so on
  2026-10-21; don't ask again.

---

## Where things are

| What                               | Where                                                                 |
| ---------------------------------- | --------------------------------------------------------------------- |
| Coverage numbers and what's left   | `docs/documentation/04-testing.md` (section 4.5)                      |
| Bugs and security fixes so far     | `docs/documentation/06-changelog-and-decisions.md`                    |
| Who may do what, secrets, privacy  | `docs/documentation/05-security.md`, `docs/product/PRD-User-Guide.md` |
| CI pipeline and the coverage floor | `infrastructure/jenkins/Jenkinsfile`                                  |
| Test stack                         | `infrastructure/docker/compose/test.yml`                              |
