# Eaglelion

Eaglelion System Group's workspace: projects, sprints, KPIs and insights for every team, in one place.

## What's inside

- **Work items, sprints, modules, views and pages** for day-to-day project work, with a live collaborative editor.
- **Teamspaces** that group people into teams, with a per-teamspace switch for who can create work items.
- **KPI framework**: versioned KPI templates with weighted dimensions, lead and director ratings, and points.
- **Executive Dashboard and Analytics**, shown to the roles that are allowed to see them.
- **Griffin**, the AI assistant for decision-ready answers with charts, plus an admin-only knowledge base.
- **Roles & permissions**: Admin, C-Suite, Director, Member, Guest and custom roles with feature permissions.
- **Security**: per-workspace two-factor sign-in with an authenticator app, and a six-month workspace activity log.

## Repository layout

| Folder            | What lives there                                                                                                                                                                                                            |
| ----------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `apps/`           | The applications: `web`, `admin` (Super Admin), `space`, `live` and `api` (Django)                                                                                                                                          |
| `packages/`       | Shared frontend libraries (types, constants, UI, editor, services, i18n...)                                                                                                                                                 |
| `infrastructure/` | Everything to build, run and deploy: Docker images and Compose stacks, Vault (settings and secrets), Jenkins (CI), and room for Kubernetes, Terraform and monitoring                                                        |
| `security/`       | Security audits and reports, scanner configuration (gitleaks, Trivy), security guides and tools                                                                                                                             |
| `docs/`           | Product guide and workflows, feature specifications, how-to guides, the API (Postman) collection, and `scripts/`: day-to-day commands (`setup.sh` once per machine, `run.sh` to run and stop the stack, `qa/` smoke checks) |
| `patches/`        | Patches applied to third-party packages by pnpm                                                                                                                                                                             |

Each of `infrastructure/`, `security/`, `docs/` and `docs/scripts/` has a README describing its layout and conventions.

## Run it locally

Requirements: Docker, Node.js 22 with pnpm, and Python 3.12 with venv.

The settings and secrets live in [HashiCorp Vault](infrastructure/vault/README.md), not in `.env` files: every part of
the app starts with its settings read from Vault.

Two scripts do everything:

```bash
./docs/scripts/setup.sh        # once per PC (safe to run again): installs what's missing (Docker, Node.js + pnpm, uv for
                               # Python 3.12), puts the settings in Vault, installs the dependencies, prepares the database
./docs/scripts/run.sh          # every day: Vault, the database, API, background jobs, Telegram bot, live server, web,
                               # Super Admin, pgAdmin, RedisInsight; prints every service's login (again: run.sh logins)
./docs/scripts/stop.sh         # stops everything it started (app processes, containers, Vault, Jenkins)
```

On a new database, open Super Admin once it runs to set up the instance. With `run.sh` running, `./seed/run.sh demo`
(or `pnpm seed demo`) adds the demo workspaces and `./seed/run.sh all` every seed; their sign-in details go to
`seed/credentials.md` (local only). `./seed/cleanup.sh --delete` removes all of it before production (`seed/README.md`).

| Service             | Address                            | Sign in                                                                       |
| ------------------- | ---------------------------------- | ----------------------------------------------------------------------------- |
| Web app             | http://localhost:13000             | your Eaglelion account                                                        |
| Super Admin         | http://localhost:13001/super-admin | the instance admin                                                            |
| API                 | http://localhost:18000/api/        |                                                                               |
| Live (pages editor) | http://localhost:13100/live        |                                                                               |
| Vault (settings)    | http://127.0.0.1:18200/ui          | Method: Username, user `admin`; password in `infrastructure/vault/.secrets/`  |
| Jenkins (CI)        | http://127.0.0.1:18080             | user `admin`; password in Vault at `secret/eaglelion/local/jenkins`           |
| RabbitMQ management | http://localhost:25673             | credentials in Vault at `secret/eaglelion/local/docker-stack`                 |
| MinIO console       | http://localhost:19090             | credentials in Vault at `secret/eaglelion/local/docker-stack`                 |
| PostgreSQL          | localhost:15433                    | credentials in Vault at `secret/eaglelion/local/docker-stack`                 |
| Redis               | localhost:16379                    | password in Vault at `secret/eaglelion/local/docker-stack` (`REDIS_PASSWORD`) |

Every service listens on this machine only (127.0.0.1), none on the network: share the app through the ngrok link.
Each install has its own random passwords (`setup.sh` generates them), Redis included. To change a setting, edit it in
the Vault UI and restart `run.sh`.

`run.sh` starts Jenkins too, in the background (its builds need a lot of memory: `./docs/scripts/run.sh --no-jenkins`
leaves it off, and `python3 infrastructure/jenkins/scripts/start.py` starts it on its own). See
[infrastructure/jenkins/README.md](infrastructure/jenkins/README.md).

Moving to a new computer: `./docs/scripts/setup.sh --export` on the old one packs the database, uploads and settings
into `plane-backup/`; copy that folder into the project on the new one and run `./docs/scripts/setup.sh` there.

## Checks and tests

```bash
pnpm check                 # format, lint and types for the frontend
```

The backend tests run in Docker; see [apps/api/tests/RUNNING_TESTS.md](apps/api/tests/RUNNING_TESTS.md).

CI is Jenkins: every commit on `main` runs [infrastructure/jenkins/Jenkinsfile](infrastructure/jenkins/Jenkinsfile)
(secret, code, dependency and image scanning, lint, format, types, translations and the security tests).

## Built with

React Router, MobX and Vite on the frontend; Django, Django REST Framework, Celery, PostgreSQL, Redis, RabbitMQ and
MinIO on the backend.
