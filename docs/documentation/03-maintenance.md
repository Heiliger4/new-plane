# 3. Maintenance

Setup, settings, day-to-day operations, deployment and rollback, and known issues. The repository's
[README](../../README-eagleup.md) has the same setup steps in short.

## 3.1 Setup

**Requirements:** Linux (Ubuntu tested), Docker with Compose v2, Node.js 22.18+ with pnpm 11, Python 3.12 with venv.

```bash
./docs/scripts/setup.sh        # once per machine (safe to run again): installs what's missing (Docker, Node.js + pnpm,
                               # uv for Python 3.12), puts the settings in Vault (the .env files then move to
                               # plane-backup/env/), installs the dependencies, migrates and registers the instance
./docs/scripts/run.sh          # every day: Vault, database, Redis, RabbitMQ, MinIO, API, Celery worker and beat,
                               # Telegram bot, live, web, Super Admin, pgAdmin, RedisInsight; prints every login
./docs/scripts/stop.sh         # stops everything started from this folder
```

**Moving to another computer:** `./docs/scripts/setup.sh --export` on the old one packs the database, uploads and
settings (from Vault) into `plane-backup/`; copy it into the project on the new one and run `./docs/scripts/setup.sh`.

| Service                   | Address                                                    |
| ------------------------- | ---------------------------------------------------------- |
| Web app                   | http://localhost:13000                                     |
| Super Admin               | http://localhost:13001/super-admin                         |
| API                       | http://localhost:18000/api/                                |
| Live (pages editor)       | http://localhost:13100/live (health: `/live/health`)       |
| Vault UI                  | http://127.0.0.1:18200/ui (Method: Username, user `admin`) |
| Jenkins                   | http://127.0.0.1:18080 (started separately)                |
| RabbitMQ / MinIO consoles | http://localhost:25673, http://localhost:19090             |

Every service listens on `127.0.0.1` only. Logins for the data stores and Jenkins are in Vault.

## 3.2 Environment variables

All settings live in Vault, one secret per component under `secret/eaglelion/<environment>/`. Change them in the
Vault UI, then restart the component (`run.sh`). Never put values in files or in this documentation; the
`.env.example` files next to each app list the names with safe example values.

### API, worker, beat, Telegram bot — `secret/eaglelion/local/api`

| Group        | Variables                                                                                                                                                                                                                                                                      | Purpose                                                     |
| ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------- |
| Core         | `DEBUG`, `SECRET_KEY`, `WEB_URL`, `APP_BASE_URL`, `ADMIN_BASE_URL`, `SPACE_BASE_URL`, `LIVE_BASE_URL` (+ `_PATH`), `CORS_ALLOWED_ORIGINS`, `TRUSTED_PROXY_COUNT`, `GUNICORN_WORKERS`                                                                                           | Django, the apps' addresses, which origins may call the API |
| Database     | `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `DATABASE_URL`                                                                                                                                                                          | PostgreSQL                                                  |
| Cache        | `REDIS_HOST`, `REDIS_PORT`, `REDIS_URL`                                                                                                                                                                                                                                        | Valkey/Redis (password in the URL)                          |
| Queue        | `RABBITMQ_HOST`, `RABBITMQ_PORT`, `RABBITMQ_USER`, `RABBITMQ_PASSWORD`, `RABBITMQ_VHOST`                                                                                                                                                                                       | Celery's broker                                             |
| Files        | `USE_MINIO`, `AWS_S3_ENDPOINT_URL`, `AWS_S3_BUCKET_NAME`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`, `MINIO_ENDPOINT_SSL`, `FILE_SIZE_LIMIT`, `SIGNED_URL_EXPIRATION`                                                                                         | MinIO / S3 and upload limits                                |
| Security     | `DATA_ENCRYPTION_KEYS` (key ring for encrypted columns), `LIVE_SERVER_SECRET_KEY`, `SESSION_COOKIE_AGE` (default 8 h), `ADMIN_SESSION_COOKIE_AGE` (default 15 min), `AUTHENTICATION_RATE_LIMIT`, `API_KEY_RATE_LIMIT`, `SECURE_SSL_REDIRECT`, `SECURE_HSTS_*`, `COOKIE_DOMAIN` | See [5. Security](05-security.md)                           |
| Housekeeping | `HARD_DELETE_AFTER_DAYS`                                                                                                                                                                                                                                                       | When soft-deleted data is removed for good                  |
| Integrations | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`, `TELEGRAM_WEBHOOK_SECRET`, `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `KPI_DATA_SOURCE_MODE`                                                                                                     | Telegram bot, Griffin (Google Gemini), KPI data sources     |

Sign-in methods, SMTP, the OpenAI key and the Unsplash key are set in **Super Admin**, stored encrypted in the
database (`instance_configurations`).

### Frontends — `secret/eaglelion/local/{web,admin,space}`

`VITE_API_BASE_URL`, `VITE_WEB_BASE_URL`, `VITE_ADMIN_BASE_URL` / `_PATH`, `VITE_SPACE_BASE_URL` / `_PATH`,
`VITE_LIVE_BASE_URL` / `_PATH`: where each app finds the others. They are built into the JavaScript, so they are
never secret.

### Live server — `secret/eaglelion/local/live`

`PORT`, `API_BASE_URL`, `WEB_BASE_URL`, `LIVE_BASE_URL`, `LIVE_BASE_PATH`, `LIVE_SERVER_SECRET_KEY` (shared with the
API), `REDIS_HOST`, `REDIS_PORT`, `REDIS_URL`.

### Docker stack — `secret/eaglelion/local/docker-stack`

`POSTGRES_*`, `PGDATA`, `REDIS_PASSWORD`, `RABBITMQ_*`, `AWS_*` (MinIO), `PGADMIN_DEFAULT_EMAIL` /
`PGADMIN_DEFAULT_PASSWORD`, and for production the proxy's `SITE_ADDRESS`, `CERT_EMAIL`, `CERT_ACME_CA`,
`CERT_ACME_DNS`, `TRUSTED_PROXIES`, `LISTEN_HTTP_PORT`, `LISTEN_HTTPS_PORT`.

### Jenkins — `secret/eaglelion/local/jenkins`

The admin password, created on Jenkins' first start.

## 3.3 Runbook

| Situation                                               | What to do                                                                                                                                                                                       |
| ------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| After a reboot nothing starts / "Vault is sealed"       | `python3 infrastructure/vault/scripts/start.py` (run.sh does it too)                                                                                                                             |
| Restart everything                                      | `./docs/scripts/stop.sh` then `./docs/scripts/run.sh`                                                                                                                                            |
| A setting changed in Vault                              | Restart `run.sh`                                                                                                                                                                                 |
| New database migrations after a pull                    | `(cd apps/api && python3 ../../infrastructure/vault/scripts/vault-run.py api -- .venv/bin/python manage.py migrate)`. run.sh doesn't migrate. Back up the tables a data migration changes first. |
| A shared package changed (`packages/*`)                 | `pnpm turbo run build --filter="./packages/*"`, then restart run.sh: Vite serves the packages' built files                                                                                       |
| Blank page in the web app                               | Stale Vite cache after a branch switch or a second stack: stop, delete `apps/web/node_modules/.vite`, start, hard-refresh                                                                        |
| Backend code changed but the worker behaves the old way | Restart run.sh: `runserver` reloads itself, the Celery worker doesn't                                                                                                                            |
| Pages show "Connection lost"                            | The live server is down: check `apps/api/logs/live.log`, `curl http://localhost:13100/live/health`                                                                                               |
| Emails not arriving                                     | Super Admin → Email (check and send a test); worker log `apps/api/logs/celery-worker.log`                                                                                                        |
| Recalculate KPI scores now                              | Settings → Performance → Leaderboard → Recalculate (or wait for the nightly run)                                                                                                                 |
| Rotate the data-encryption key                          | Put a new key **first** in `DATA_ENCRYPTION_KEYS` in Vault (`k2:<key>,k1:<key>`: the first encrypts, all decrypt), restart, run `manage.py rotate_data_encryption`, then remove the old key      |
| Check the code like CI does                             | `python3 infrastructure/jenkins/scripts/start.py`, then Build Now on the `eaglelion` job                                                                                                         |

**Logs:** `apps/api/logs/` (`dev.log`, `celery-worker.log`, `live.log`, `telegram-bot.log`, `web-dev.log`,
`budget.log`). Vault's audit log is in the `eaglelion-vault_logs` Docker volume.

**Backups (to set up for production):** PostgreSQL (`pg_dump`, daily, kept off the machine), the MinIO `uploads`
bucket, and Vault (Raft snapshot plus the unseal keys, held by different people). Today only the export script for
moving machines exists.

## 3.4 Deployment

There is no deployed environment and no automated deployment yet; CI (Jenkins) only checks code. The production
stack is prepared in `infrastructure/docker/compose/production.yml`. Deploying it:

1. **Prepare the server:** Docker, a DNS name pointing at it, ports 80/443 open (nothing else), Vault reachable with
   TLS and the production settings under `secret/eaglelion/production/` (new random secrets: never reuse local ones;
   `DEBUG=0`, `SECURE_SSL_REDIRECT=1`, HSTS on, real `CORS_ALLOWED_ORIGINS` and base URLs).
2. **Check out a release:** tag a commit on `main` that passed Jenkins (`git tag v2026.10.20 && git push --tags`; there are no tags yet) and check it out on the server.
3. **Build:** `docker compose -f infrastructure/docker/compose/production.yml build`.
4. **Back up** the database before any release with migrations.
5. **Start:** with the settings from Vault, for example
   `python3 infrastructure/vault/scripts/vault-run.py --files docker-stack,api,live -- docker compose -f infrastructure/docker/compose/production.yml up -d`.
   The `migrator` service runs the migrations before the API serves traffic; the `proxy` gets TLS certificates.
6. **Verify:** sign in, open a project and a page (live editing), upload a file, send a test email from Super Admin,
   check `docker compose ... ps` and the logs.

Before the first real deployment: give the production stack its own project name and keep data volumes per
environment, decide on managed data stores (e.g. PostgreSQL, Redis, S3-compatible storage) or the bundled
containers, and set up the backups in 3.3.

## 3.5 Rollback

1. **Code only (no migrations in the release):** check out the previous release tag, rebuild, `up -d`. Images are
   rebuilt from source, so keep the previous release's images tagged to roll back without rebuilding.
2. **Release with migrations:** migrations that only add things are safe to leave in place with the older code.
   Otherwise either reverse them (`manage.py migrate db <previous_migration>`, only for migrations written to be
   reversible) or restore the database backup taken in step 4 of the deployment, then deploy the previous tag.
   Data migrations (for example 0151, the estimate scale) don't undo their data changes; restore from the backup.
3. **Settings:** Vault keeps every version of each secret; roll back a bad setting in the Vault UI and restart.
4. After a rollback, write down what happened and why in the changelog.

## 3.6 Known issues

| Issue                                                              | Effect                                                                   | Workaround / plan                                                   |
| ------------------------------------------------------------------ | ------------------------------------------------------------------------ | ------------------------------------------------------------------- |
| The test stack's MinIO never becomes healthy                       | `docker compose -f test.yml up` aborts                                   | Run tests with `--no-deps` (section 4.2); the tests don't use MinIO |
| `test_postman_collection_app.py` fails in the test container       | It needs `docs/`, which isn't mounted                                    | Deselected in local runs and in CI                                  |
| The dev API runs with `DEBUG=1`                                    | Error pages show code and settings; dangerous behind the ngrok tunnel    | The tunnel is for testing only and will be removed                  |
| `GET /api/users/last-visited-workspace/` returns 500               | Unused by the apps                                                       | To fix or remove                                                    |
| No frontend unit-test runner                                       | Frontend changes are covered by type checks, lint and manual checks only | Add Vitest when frontend logic grows                                |
| No CD, no deployed staging                                         | Deployments are manual (3.4)                                             | Plan CD in Jenkins and a staging environment                        |
| Vault is local-only (HTTP, saved unseal keys)                      | Fine for one machine, not for production                                 | Production Vault: TLS, auto-unseal with a KMS, OIDC/AppRole         |
| Griffin and the Telegram bot send work data to Google and Telegram | Expected for those features                                              | Turn them off where that's not acceptable (section 5.4)             |
| `infrastructure/README.md` still mentions `.env` files for Compose | Outdated wording                                                         | Settings come from Vault (`vault-run.py --files`)                   |
| `pgAdmin` and `RedisInsight` images use `latest`                   | Not pinned                                                               | Pin versions (dev tools only, stopped by run.sh)                    |
