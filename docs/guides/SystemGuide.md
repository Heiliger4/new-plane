# Plane Custom - Complete Local Development & Infrastructure Guide

## 1. Quick Start: How to Run All Services & Tasks

### Step 1: Start Infrastructure Containers (Docker)

Ensure Docker is running, then execute:

```bash
docker compose -f infrastructure/docker/compose/local.yml up -d plane-db plane-redis plane-mq plane-minio plane-pgadmin plane-redisinsight
```

---

### Step 2: Start Backend API & Background Workers (Host Native)

#### 2.1 Backend API Server (Django DRF)

In terminal #1:

```bash
cd /home/penguin/Videos/work/plane-custom/apps/api
source .venv/bin/activate
python manage.py runserver 0.0.0.0:8000
```

#### 2.2 Celery Worker (Background Tasks & Timer Signals)

In terminal #2:

```bash
cd /home/penguin/Videos/work/plane-custom/apps/api
source .venv/bin/activate
celery -A plane.bgtasks worker -l info
```

#### 2.3 Celery Beat (Scheduled KPI Evaluations)

In terminal #3:

```bash
cd /home/penguin/Videos/work/plane-custom/apps/api
source .venv/bin/activate
celery -A plane.bgtasks beat -l info
```

---

### Step 3: Start Frontend Applications (Next.js Monorepo)

In terminal #4 (Repository Root):

```bash
cd /home/penguin/Videos/work/plane-custom
pnpm dev
```

_(This starts both **Web UI** on port 3000 and **Admin UI** on port 3001)_

---

## 2. All Service URLs & Master Credentials Table

| Service / Tool                                           | Web UI Link                                                            | Container / Host Address                                                                                          | Username / Access Key                                        | Password / Secret Key                             | Connection Notes                                            |
| :------------------------------------------------------- | :--------------------------------------------------------------------- | :---------------------------------------------------------------------------------------------------------------- | :----------------------------------------------------------- | :------------------------------------------------ | :---------------------------------------------------------- |
| **PostgreSQL Database**<br>_(Managed via pgAdmin 4)_     | [http://localhost:5050](http://localhost:5050)                         | **pgAdmin**: `localhost:5050`<br>**Host Direct**: `localhost:5433`<br>**Docker Network**: `plane-db:5432`         | **pgAdmin Login**: `admin@plane.com`<br>**DB User**: `plane` | **pgAdmin Pass**: `plane`<br>**DB Pass**: `plane` | Database Name: `plane`                                      |
| **Redis / Valkey Cache**<br>_(Managed via RedisInsight)_ | [http://localhost:5540](http://localhost:5540)                         | **RedisInsight**: `localhost:5540`<br>**Host Direct**: `localhost:6379`<br>**Docker Network**: `plane-redis:6379` | _(Leave Blank)_                                              | _(Leave Blank)_                                   | Database Index: `0`<br>Host for RedisInsight: `plane-redis` |
| **RabbitMQ Queue**                                       | [http://localhost:15672](http://localhost:15672)                       | **Management UI**: `localhost:15672`<br>**AMQP Port**: `5672`                                                     | `plane`                                                      | `plane`                                           | Virtual Host: `plane`                                       |
| **MinIO S3 Storage**                                     | [http://localhost:9090](http://localhost:9090)                         | **Console UI**: `localhost:9090`<br>**S3 API Endpoint**: `localhost:9000`                                         | `access-key`                                                 | `secret-key`                                      | S3 Bucket: `uploads`                                        |
| **Plane Web App**                                        | [http://localhost:3000](http://localhost:3000)                         | `localhost:3000`                                                                                                  | Created via Signup                                           | Created via Signup                                | User Interface                                              |
| **Plane Admin (Super Admin)**                            | [http://localhost:3001/super-admin](http://localhost:3001/super-admin) | `localhost:3001`                                                                                                  | Instance Owner                                               | Instance Owner                                    | Instance Settings                                           |

---

## 3. Useful Helper Commands

### Check All Active Docker Containers

```bash
docker ps
```

### Apply Database Migrations (Host Native)

```bash
cd /home/penguin/Videos/work/plane-custom/apps/api
source .venv/bin/activate
python manage.py migrate
```

### Recompile Workspace Packages

```bash
cd /home/penguin/Videos/work/plane-custom
pnpm build
```
