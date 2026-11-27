# Seed

Demo and sample data for development databases: the demo workspaces, the EagleLion dataset, sample project work,
activity log entries, profile pictures, random demo data, and the starter project a new workspace gets. Nothing here is
part of the production image (it is built from `apps/api` only), so production starts without any of it.

`seed` is a Django app. The API installs it only when it can import it (`plane/settings/common.py`, `SEED_INSTALLED`):
`seed/run.sh` puts it on `PYTHONPATH`, the local Docker stack mounts it at `/code/seed`
(`infrastructure/docker/compose/local.yml`, the `api` and `worker` services) and so does the test stack (`test.yml`).

## Run a seed

The app must be set up (`./docs/scripts/setup.sh`) and running (`./docs/scripts/run.sh`). Settings come from Vault, as
for the app itself. Anything after the subcommand is passed on to the command.

```bash
./seed/run.sh help                         # what's below
./seed/run.sh demo                         # the EagleLion and Star Pay demo workspaces (also: setup.sh --seed-demo)
./seed/run.sh eaglelion                    # the EagleLion dataset
./seed/run.sh scenarios --project NFLX     # sample work for one project; --clear removes it again
./seed/run.sh activity --workspace SLUG    # sample activity log entries; --clear removes them again
./seed/run.sh deadlines --workspace SLUG   # sample missed-deadline cases and approvals; --clear removes them again
./seed/run.sh pictures [--all]             # profile pictures for people without one (--all: replace drawn ones too)
./seed/run.sh dummy                        # random demo data; asks for the workspace and counts
./seed/run.sh workspace SLUG               # the starter project, for a workspace created without the seed app
./seed/run.sh all                          # every seed but dummy: demo, eaglelion, scenarios (NFLX), activity, pictures
```

`pnpm seed <subcommand>` from the repo root does the same.

Running a seed again adds nothing twice. `all` runs every seed except `dummy`, whose random data carries no mark, so
`cleanup.sh` couldn't tell it from real work; `all` is fully undone by `cleanup.sh --delete`.

**Sign-in details.** Every account a seed creates (the demo people and the `seed_eaglelion` people) gets its own
temporary password, changed at the first sign-in. They're written to `seed/credentials.md`: name, email, workspaces,
role and password, one row per account. The file is local only: git-ignored, readable by you only (0600), and made
again with the same passwords when you seed again. An account that already existed is never given a password.

**New workspaces.** Wherever the seed app is installed, a workspace created in the app gets a starter project (states,
labels, sprints, modules, work items, a view and pages) from `tasks/workspace_seed.py` and `data/workspace/*.json`,
in the background. Without the seed app (production) a new workspace starts empty.

**Vault.** Seeding and cleaning up never write to Vault or delete from it: they only read the app's settings
(database, storage) the way `docs/scripts/run.sh` does, so the Telegram token and every other setting stay as they are.
A `secret/eaglelion/local/seed-accounts` secret from an earlier version isn't used any more: delete it in the Vault UI
whenever you like.

## Clean up before production

`seed/cleanup.sh` (or `pnpm seed:cleanup`) removes what the seeds added and nothing else. On its own it only lists
what it would remove; `--delete` removes it, after you type `delete` (`--no-input` skips the question, for scripts).
`--only workspaces,starter,scenarios,activity,deadlines,pictures,accounts` picks categories. Back up first
(`./docs/scripts/setup.sh --export`): the rows are deleted for good, and their stored files with them.

| Category     | Removed                                                                                                    |
| ------------ | ---------------------------------------------------------------------------------------------------------- |
| `workspaces` | the seed workspaces, whole, when everything in them is seed data (else only the seed's untouched projects) |
| `starter`    | the starter project of every workspace, while nobody has worked in it, and then its bot                    |
| `scenarios`  | `seed_project_scenarios` samples, in any project                                                           |
| `activity`   | `seed_activity_log` samples, in any workspace                                                              |
| `deadlines`  | `seed_deadlines` sample cases (with their history) and due date changes, in any workspace                  |
| `pictures`   | the portraits, drawn faces and covers a seed gave to anyone                                                |
| `accounts`   | every seed account, and its row in `seed/credentials.md` (the file goes when no seed account is left)      |

It never removes your own account, any other account that isn't a seed account, a seed account that owns a workspace
with real work in it, or the only instance admin, and never real work: a seed workspace or project with real work in
it is kept (only its seed rows go) and listed with the reason. It can't remove what `create_dummy_data` made (nothing
marks it) or the instance name and Super Admin `seed_eaglelion` set: it tells you about them every time.

## What's where

```
seed/
├── run.sh                  the entry point above
├── cleanup.sh              removes the seed data again (seed_cleanup)
├── management/commands/    seed_demo_workspaces, seed_eaglelion, seed_project_scenarios, seed_activity_log,
│                           seed_profile_pictures, create_dummy_data, seed_cleanup
├── data/                   data only: eaglelion.py, demo_workspaces.py, workspace/*.json (a new workspace's start)
├── lib/                    shared helpers: images.py (drawn avatars, covers, medals), profile_pictures.py,
│                           demo_performance.py (the performance side of the demo workspaces),
│                           cleanup.py (what counts as seed data, and removing it), credentials.py
├── tasks/                  Celery tasks: dummy_data.py, workspace_seed.py
├── credentials.md          the seed accounts' sign-in details (made by the seeds; local only, git-ignored)
└── tests/                  their tests (using the API suite's fixtures, see tests/conftest.py)
```

## Tests

They run with the rest of the API suite in the test stack (`apps/api/tests/RUNNING_TESTS.md`), or on their own:

```bash
export EAGLELION_API_ENV_FILE=$PWD/apps/api/.env.example
docker compose -f infrastructure/docker/compose/test.yml run --rm api-tests pytest seed/tests
```
