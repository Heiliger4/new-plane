# Infrastructure

Everything needed to build, run and deploy Eaglelion. Application code stays in `apps/` and `packages/`; this folder
holds how it is packaged and where it runs.

```
infrastructure/
├── docker/
│   ├── compose/              Docker Compose stacks (run from the repo root)
│   │   ├── local.yml         services for local development (database, Redis, RabbitMQ, MinIO, admin tools)
│   │   ├── test.yml          the isolated stack the backend test suite runs in
│   │   ├── production.yml    the full production / staging stack
│   │   ├── .env              the stacks' settings (database, Redis, RabbitMQ, MinIO): not committed
│   │   └── .env.example      the template for it (docs/scripts/setup.sh copies it)
│   ├── web/, admin/, space/, live/   the app images: Dockerfile + Dockerfile.dockerignore (built from the repo root)
│   ├── proxy/                the Caddy reverse proxy image (TLS, security headers, routing)
│   └── telegram-bot-api/     the self-hosted Telegram Bot API server image
├── vault/                    HashiCorp Vault: the settings and secrets store (see vault/README.md)
├── jenkins/                  Jenkins: CI, the checks every commit on main must pass (see jenkins/README.md)
├── kubernetes/               (reserved) manifests or Helm charts
├── terraform/                (reserved) cloud infrastructure as code
└── monitoring/               (reserved) dashboards, alerts, log and metrics configuration
```

The web, admin, space and live images are built from the repo root (they need the shared packages), so each has a
`Dockerfile.dockerignore` next to its Dockerfile, the only place Docker looks besides the build root. Keep the four
identical (`docs/scripts/qa/check-dockerignore.sh`, also run in CI). The API image is built from `apps/api` with
`apps/api/Dockerfile.api`.

## Running a stack

```bash
docker compose -f infrastructure/docker/compose/local.yml up -d          # local services (docs/scripts/run.sh does this)
docker compose -f infrastructure/docker/compose/test.yml run --rm api-tests pytest   # backend tests
docker compose -f infrastructure/docker/compose/production.yml up -d     # production / staging
```

All stacks use the project name `eagleup`, so their containers, networks and data volumes
(`eagleup_pgdata`, `eagleup_uploads`...) are the same wherever the files live. (Before the rename the name was
`plane-custom`; its old `plane-custom_*` volumes are not used any more and are left alone as a backup.)

## Adding something new

- A new image: `docker/<name>/Dockerfile`, plus its service in the compose file that runs it.
- A new environment (staging, a cloud cluster): its own folder under `kubernetes/` or `terraform/`, one per
  environment, with secrets supplied by the platform, never committed.
- Keep secrets out of this folder: compose files read them from `.env` files that are not committed.
