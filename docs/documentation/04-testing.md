# 4. Testing Notes

## 4.1 What is tested

| Layer                                  | Tool                                                      | Where                                           | Size                          |
| -------------------------------------- | --------------------------------------------------------- | ----------------------------------------------- | ----------------------------- |
| Backend unit tests                     | pytest + pytest-django                                    | `apps/api/plane/tests/unit/`                    | 262 tests in 29 files         |
| Backend contract tests (app API)       | pytest, DRF test client                                   | `apps/api/plane/tests/contract/app/`            | 487 tests in 45 files         |
| Backend contract tests (public API v1) | pytest, API-key client                                    | `apps/api/plane/tests/contract/api/`            | 58 tests in 12 files          |
| Smoke tests                            | pytest                                                    | `apps/api/plane/tests/smoke/`                   | 2 tests                       |
| Migration test                         | pytest with migrations on                                 | `contract/app/test_estimate_scale_migration.py` | runs only with `--migrations` |
| Frontend                               | TypeScript (`tsc`), OxLint, oxfmt, translation sync check | `apps/*`, `packages/*`                          | every app and package         |

Parametrized tests expand to about **1,000 backend test cases**; the last full run passed all of them.

Markers (`apps/api/pytest.ini`): `unit`, `contract`, `smoke`, `slow`. Test conventions and fixtures:
`apps/api/tests/TESTING_GUIDE.md`; the Docker walkthrough: `apps/api/tests/RUNNING_TESTS.md`.

## 4.2 Running the backend tests

The tests run in an isolated Docker stack (`infrastructure/docker/compose/test.yml`) with its own throwaway database,
Redis and RabbitMQ. They use the **example settings**, never the real ones from Vault. From the repository root:

```bash
export EAGLELION_API_ENV_FILE=$PWD/apps/api/.env.example HOST_UID=$(id -u)
docker compose -f infrastructure/docker/compose/test.yml up -d test-db test-redis test-mq

# whole suite (the test MinIO doesn't start, hence --no-deps; the code is mounted so no rebuild is needed)
docker compose -f infrastructure/docker/compose/test.yml run --no-deps --rm \
  -v "$PWD/apps/api/plane:/code/plane" -v "$PWD/apps/api/templates:/code/templates" \
  api-tests pytest --create-db --deselect plane/tests/contract/app/test_postman_collection_app.py

# a subset
docker compose -f infrastructure/docker/compose/test.yml run --no-deps --rm -v "$PWD/apps/api/plane:/code/plane" \
  api-tests pytest -m unit
docker compose -f infrastructure/docker/compose/test.yml run --no-deps --rm -v "$PWD/apps/api/plane:/code/plane" \
  api-tests pytest plane/tests/contract/app/test_estimate_scale_app.py -k lock

# data migrations (the suite runs with --nomigrations; this builds the database from every migration, ~2 minutes)
docker compose -f infrastructure/docker/compose/test.yml run --no-deps --rm -v "$PWD/apps/api/plane:/code/plane" \
  api-tests pytest --migrations --create-db plane/tests/contract/app/test_estimate_scale_migration.py

# tear down
docker compose -f infrastructure/docker/compose/test.yml down -v
```

A full run takes about 7–8 minutes. `test_postman_collection_app.py` needs `docs/`, which isn't mounted, so it is
deselected locally.

## 4.3 Running the frontend checks

```bash
pnpm turbo run build --filter="./packages/*"      # the apps type-check against the packages' built files
pnpm turbo run check:format check:lint check:types --continue
(cd apps/web && pnpm run check:types)             # one app (generates its route types, then tsc)
pnpm dlx tsx packages/i18n/scripts/sync-check.ts --ci   # translations complete in every language
```

There is no frontend unit-test runner yet; frontend behaviour is checked by type checks, lint and by trying the
change in the browser (the built-in browser or a real one) against the running dev stack.

## 4.4 What CI runs

Jenkins (`infrastructure/jenkins/Jenkinsfile`) runs on every new commit on `main`: Gitleaks, Semgrep, Trivy, pnpm
audit, pip-audit, Bandit, Ruff, the frontend format/lint/types/translation checks, a Trivy scan of the API image,
and the **whole backend test suite with a coverage floor** (stage "Backend tests and coverage":
`--cov-fail-under=94`). The build fails when any backend test fails or line coverage drops below the floor.

The suite includes the security regression tests: the access-rule tests, `test_every_route_outsider_app` (every
workspace route called by someone from another workspace, and every project route by a colleague outside the
project: none may show or change the victim's data; new routes are covered automatically),
`test_outsider_access_app`, sign-in and two-factor, account enumeration, key rotation and the security
hardening/alerts tests.

## 4.5 Coverage

Measured on the full backend suite:

| Measured                   | Statements | Missed | Line coverage | Result                 |
| -------------------------- | ---------- | ------ | ------------- | ---------------------- |
| 2026-10-20, before         | 32,048     | 11,109 | 65 %          | 1,003 passed, 0 failed |
| 2026-10-20, after the push | 32,048     | 6,145  | 80.8 %        | 1,452 passed, 0 failed |
| 2026-10-21, second push    | 32,038     | 4,284  | 86.6 %        | 1,597 passed, 0 failed |
| 2026-10-21, easy areas     | 31,549     | 3,942  | 87.5 %        | 1,627 passed, 0 failed |
| 2026-10-21, critical areas | 31,675     | 3,421  | 89.2 %        | 1,746 passed, 0 failed |
| 2026-10-21, the others     | 31,756     | 2,153  | 93.2 %        | 1,930 passed, 0 failed |
| 2026-10-21, the rest       | 31,794     | 1,890  | **94.1 %**    | 1,997 passed, 0 failed |

**What the remaining ~6 % is** (1,890 lines, measured 2026-10-21). Most of it is defensive code (outages,
providers we don't run) or code that can't run (below):

| Area (uncovered lines)    | Mostly                                                                                     |
| ------------------------- | ------------------------------------------------------------------------------------------ |
| App screens (≈390)        | Less-used branches of Plane's original views; refusals the permission classes answer first |
| Helpers (≈380)            | The old permission copies, filter-engine refusals answered earlier, `except` branches      |
| Serializers (≈330)        | Unused public-page and public API serializers, `IntegrityError` branches                   |
| Background jobs (≈240)    | `except` branches of notifications, activity log, version sync, webhooks, seeding          |
| Models, sign-in (≈240)    | Model helpers, defensive sign-in branches (outages, providers we don't run)                |
| Public API, pages (≈170)  | The `PUT` upsert, less-used `/api/v1/` parameters                                          |
| Commands, the rest (≈140) | `seed_eaglelion` branches, licence checks, middleware                                      |

Code that exists but can't run (left untested, listed for removal): the old copies of the permission classes in
`plane/utils/permissions/{base,project,workspace}.py` (the live ones are in `plane/app/permissions`; only `ROLE` and
four identical classes are imported from the copies), the `throttle_failure_view` methods in
`plane/authentication/rate_limit.py` (DRF never calls them), `two_factor.forget_session`, the dict branches of
`DynamicBaseSerializer._filter_fields` (expand is always a list of names), and the `PUT` upsert of
`IssueListCreateAPIEndpoint` (its route allows only GET and POST). Also never reached (found 2026-10-21):
`plane/space/serializer/intake.py` (public intake uses the app's serializers), the public-page
`IssueCreateSerializer` and `IssueLinkSerializer.create`, `ProjectSerializer.validate`/`create` in
`plane/api/serializers/project.py` (output only), `ProjectAdvanceAnalyticsStatsEndpoint.get_project_issues_stats`,
`UserAssetEndpoint.asset_delete` (public API), the draft `description_binary` check (the field is read-only), and the
"move from another module" branch of the public API module work item route (its id comparison never matches, so
work items are added to the module and stay in their other modules, as in the app).

**Development-only tools to remove later.** `create_dummy_data` with `seed/tasks/dummy_data.py` (demo data) and
`export_postman_collection` (the Postman collection in `docs/api/postman`) are kept for now because they're useful
while developing; nothing in production uses them. Remove them before going live (and their tests in
`seed/tests/test_dummy_data.py` and `tests/unit/test_operator_commands.py`, plus the Postman test that CI deselects).

Some lines will never run in tests on purpose: `except` branches for a dropped database or network connection and
code paths for services we don't run (cloud storage providers). Plain 100 % is not a goal; the goal is that
everything that decides **who may do what** and everything that **changes data** is tested, which it now is for
every route (the outsider sweep) and for each permission rule.

The CI floor is **94 %**. When coverage goes up, raise the floor in `infrastructure/jenkins/Jenkinsfile`; never
lower it to make a build pass.

Configuration: `apps/api/.coveragerc` (tests, migrations, settings, `urls.py`, `wsgi.py`/`asgi.py` are excluded).
Measure it with:

```bash
docker compose -f infrastructure/docker/compose/test.yml run --no-deps --rm -v "$PWD/apps/api/plane:/code/plane" \
  -v "$PWD/apps/api/templates:/code/templates" api-tests \
  pytest --create-db --deselect plane/tests/contract/app/test_postman_collection_app.py --cov=plane --cov-report=term
```

**Expectations**

- Every feature and every bug fix comes with tests (`AGENTS.md`); a bug fix starts with a test that fails without it.
- New backend code: every endpoint has contract tests for the allowed case **and** for each refusal (wrong role,
  locked state, invalid input); domain rules have unit tests. Aim for **at least 80 % line coverage on new and
  changed backend modules** (the new estimate-scale module, for example, is covered by unit, contract and migration
  tests).
- Overall coverage must not go down with a change (CI enforces the floor). What is still uncovered is mostly
  Plane's original code (demo-data and export jobs, management commands, some provider sign-in screens); raise it
  when touching those areas.
- Security-relevant code (authentication, permissions, encryption, privacy) is tested for the refusal paths:
  someone with the wrong role, someone outside the project, someone from another workspace.
- Data migrations get a migration test with real-looking old data (run with `--migrations`), and the affected tables
  are backed up before running the migration on a real database.
- A test must fail without the change it covers: check it once against the old code.
- The full backend suite and the frontend checks pass before anything is merged to `main`.
