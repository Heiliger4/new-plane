# 1. High-Level Design (HLD)

Eaglelion is Eaglelion System Group's project-management and performance platform: work items, sprints, modules,
pages, teamspaces, KPIs, an executive dashboard and an AI assistant (Griffin), for every workspace in the group.

It is built on Plane Community Edition v1.4.2 (open source, AGPL-3.0), extended and rebranded. Plane's core (work
items, cycles, modules, pages, views, intake) is kept; everything Eaglelion-specific is added around it.

## 1.1 Architecture

```mermaid
flowchart LR
    user([People in a browser])
    tg([Telegram])

    subgraph edge[Edge]
        proxy[Caddy reverse proxy<br/>TLS, security headers, routing]
    end

    subgraph frontends[Frontends - React SPAs]
        web[web<br/>the main app]
        admin[admin<br/>Super Admin]
        space[space<br/>public project pages]
    end

    subgraph backend[Backend]
        api[api<br/>Django + DRF]
        live[live<br/>real-time page editing<br/>Node + Hocuspocus]
        worker[worker<br/>Celery]
        beat[beat<br/>Celery scheduler]
        bot[Telegram bot]
    end

    subgraph data[Data stores]
        pg[(PostgreSQL 15)]
        redis[(Valkey / Redis 7)]
        mq[(RabbitMQ 3.13)]
        s3[(MinIO / S3<br/>files)]
    end

    vault[(HashiCorp Vault<br/>settings and secrets)]

    user --> proxy
    proxy --> web & admin & space
    proxy --> api
    proxy --> live
    web & admin & space -->|/api, /auth| api
    web -->|WebSocket| live
    live -->|load / save pages| api
    api --> pg & redis & s3
    api -->|tasks| mq --> worker
    beat --> mq
    worker --> pg & s3
    worker -->|SMTP| mail([Mail server])
    bot <--> tg
    bot --> api
    vault -. settings at start .-> api & live & worker & web & admin & space
```

## 1.2 Main components

| Component                         | Technology                                                              | Role                                                                                                                                              |
| --------------------------------- | ----------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| **web** (`apps/web`)              | React 18, React Router 7, Vite 8, MobX, SWR, Tailwind 4                 | The app people use every day: work items, sprints, pages, teamspaces, KPIs, dashboards, settings                                                  |
| **admin** (`apps/admin`)          | Same stack                                                              | Super Admin: instance-wide settings (email, sign-in methods, AI, images, workspaces) for instance admins                                          |
| **space** (`apps/space`)          | Same stack                                                              | Public pages for projects an admin publishes: readable with the link; comments, reactions, votes and intake requests (signed in) when switched on |
| **live** (`apps/live`)            | Node 22, Express 4, Hocuspocus 2 (Y.js)                                 | Real-time collaborative editing of pages; checks access with the API and saves through it                                                         |
| **api** (`apps/api`)              | Python 3.12, Django 5.2, Django REST Framework 3.17, Gunicorn/Uvicorn   | All business logic, permissions, the REST API (`/api/`, `/api/v1/`, `/api/public/`, `/api/instances/`, `/auth/`)                                  |
| **worker**                        | Celery 5.5                                                              | Background work: emails, notifications, exports, KPI calculation, Telegram messages, webhooks, clean-ups                                          |
| **beat**                          | Celery beat                                                             | Schedules recurring jobs (section 1.6)                                                                                                            |
| **Telegram bot**                  | Python (`manage.py telegram_bot`) + self-hosted Telegram Bot API server | Notifications and quick actions in Telegram                                                                                                       |
| **proxy**                         | Caddy 2.11 (`infrastructure/docker/proxy`)                              | Production entry point: TLS certificates, security headers, routing to the apps                                                                   |
| **Shared packages** (`packages/`) | TypeScript                                                              | Types, constants, UI kit (`ui`, `propel`), editor, services, i18n, utils used by all frontends                                                    |

## 1.3 Data stores

| Store                     | Used for                                                                                        | Notes                                                              |
| ------------------------- | ----------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| **PostgreSQL 15.7**       | All application data, including sessions (about 130 models, 150+ migrations)                    | Sensitive columns encrypted at rest (AES-256-GCM, section 5)       |
| **Valkey 7.2 (Redis)**    | Cache (including rate-limit counters), the KPI calculation lock, the live server's shared state | Password-protected                                                 |
| **RabbitMQ 3.13**         | Celery task queue                                                                               |                                                                    |
| **MinIO (S3-compatible)** | Uploaded files: attachments, avatars, covers, exports                                           | Browsers upload and download through short-lived signed URLs       |
| **HashiCorp Vault**       | Every setting and secret of every component                                                     | The only copy of the settings; apps read it at start (section 1.5) |

## 1.4 Deployment setup

**Today (development):** one machine runs everything. `docs/scripts/run.sh` starts and unseals Vault, starts
PostgreSQL, Redis, RabbitMQ and MinIO in Docker (`infrastructure/docker/compose/local.yml`), then runs the API, one
Celery worker, the Telegram bot, the live server and the web and admin dev servers on the host, each with its
settings from Vault. Every port listens on `127.0.0.1` only. For demos the app is shared through an ngrok tunnel
(branch `ngrok-tunnel`, testing only; it never goes to `main`).

**Production / staging (prepared, not yet deployed):** `infrastructure/docker/compose/production.yml` runs every part
as a container: `web`, `admin`, `space`, `live`, `api`, `worker`, `beat-worker`, a one-shot `migrator`, the four
data stores, the Telegram Bot API server and the Caddy `proxy` (the only service with public ports, 80/443). Images
are built from the repo (`infrastructure/docker/<app>/Dockerfile`, `apps/api/Dockerfile.api`).

**CI:** Jenkins (`infrastructure/jenkins`) checks every commit on `main`. There is no automated deployment (CD) yet.

## 1.5 How settings reach the apps

```mermaid
sequenceDiagram
    participant S as run.sh / compose
    participant R as vault-run.py
    participant V as Vault
    participant A as App (api, live, web...)
    S->>R: start component "api"
    R->>V: sign in as eaglelion-app (read-only, 5-minute token)
    V-->>R: settings for secret/eaglelion/local/api
    R->>V: revoke the token
    R->>A: start the program with the settings as environment variables
```

No `.env` file with secrets exists on disk. Docker Compose, which needs files, gets them in a private in-memory folder
(`/run/user/<uid>`, mode 600) that is deleted when the command ends.

## 1.6 Key flows

- **Sign-in:** email + password (or one-time code), then two-factor (authenticator app) where the workspace requires
  it. The session is an HTTP-only cookie, 8 hours. Super Admin uses a separate cookie that lasts 15 minutes.
- **Everyday work:** the web app calls the API with the session cookie; the API checks role and feature permissions,
  writes to PostgreSQL, records activity, and queues follow-up work (notifications, emails, webhooks) for the worker.
- **Pages:** the browser opens a WebSocket to `live`, which asks the API whether the person may read or edit the page,
  merges everyone's edits (Y.js) and saves the document through the API.
- **Files:** the API hands out a signed upload URL; the browser uploads straight to MinIO; downloads use signed,
  short-lived URLs too.
- **Recurring jobs (beat):** email notification batches every 5 minutes; nightly KPI recalculation, activity-log
  trimming (6 months kept), auto-archive/close, and clean-up of old API, email, webhook, page-version and export data.

## 1.7 Key decisions

The reasons behind these are in [6. Changelog and architecture decisions](06-changelog-and-decisions.md).

1. **Build on Plane CE** rather than from scratch, keeping its core and adding Eaglelion features around it.
2. **Vault is the only store of settings and secrets**: no `.env` files, read-only app login, short-lived tokens.
3. **Everything listens on localhost in development**; production exposes only the reverse proxy.
4. **Jenkins on our own machine** for CI, with every check in throwaway containers; GitHub Actions turned off.
5. **One workspace estimate scale** drives both planning and KPI scoring (task weights removed).
6. **Workspace admins are admins in every project**; members can be project admins; guests stay guests.
7. **No data leaves without an explicit choice**: Plane's telemetry, PostHog, the GitHub version check, Microsoft
   Clarity and outside images in emails were removed.
8. **Defence in depth**: per-workspace 2FA, encrypted columns, optional encrypted API responses, origin checks,
   strict headers, activity log, short Super Admin sessions.
