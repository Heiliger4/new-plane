# EagleUp CI/CD, GitOps and Kubernetes: the plan

Version 4, 2026-10-27. Follows KP's spec, the company's standard Jenkinsfile and the company's kubeadm cluster
guide. Written against the eagleup repository as it is today (`main` at `5f15cba`). Nothing is implemented yet.
Implementation starts when KP gives the okay and the Docker Hub access; commits stay local until KP says to push.

---

## Implemented (2026-10-28): what differs from the plan below

The plan was built as written, with these changes found during the build. `guide.md` describes the result.

| Plan                                  | Built                                                                                                  | Why                                                                                                  |
| ------------------------------------- | ------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------- |
| One Docker Hub repository per service | one private repository `santos44/eagleup`, tag `<service>-<env>-<sha>`                                 | the free plan allows one private repository; switch with `IMAGE_REPO_PER_SERVICE` in the Jenkinsfile |
| BuildKit agent pods                   | a Docker-in-Docker builder (privileged, alone in `jenkins`, network-policied) shared by the build pods | the existing checks run `docker run` and Docker Compose; rootless BuildKit stays a follow-up         |
| `migrator` as its own app             | backup and migration are PreSync hooks of the `api` app                                                | an Argo CD app made only of hooks never syncs                                                        |
| Proxy (Caddy) container               | Traefik Ingress rules and middlewares                                                                  | as agreed: routing and TLS at the Ingress                                                            |
| Grafana alerts to Telegram            | alerts shown in Grafana until a bot token is in Vault                                                  | Grafana refuses to start with an empty Telegram contact point                                        |
| Pipelines block on any finding        | same, with dated, documented exceptions for 11 npm advisories and 7 image CVEs (until 2026-11-11)      | they predate this work; upgrading them is an app change (guide.md §13)                               |
| Laptop Git stand-in                   | GitLab from the start of the real runs                                                                 | KP allowed GitLab; `local-git-server.py` stays only for offline use                                  |

## 0. Decisions

| Topic                   | Decision                                                                                                                                   |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| Source control          | GitLab                                                                                                                                     |
| Branches                | `feature/*` (local) → **`qa`** → **`main`** (`main` is prod)                                                                               |
| Environments            | two: QA and PROD, namespaces `qa` and `prod`                                                                                               |
| Where infra lives       | **everything under `infrastructure/`** in the eagleup repo (section 2)                                                                     |
| Cluster                 | kubeadm on 2 VPS (1 master, 1 worker), following the company guide; **kind** with the same 2-node shape on this laptop                     |
| Platform in the cluster | Argo CD, Jenkins, Vault, MinIO, Traefik, Grafana + Prometheus, installed with Helm                                                         |
| Namespaces              | five: `argocd`, `jenkins`, `platform`, `qa`, `prod`                                                                                        |
| Pipeline                | **one multistage, multibranch Jenkinsfile** in the company's format; the branch decides the environment and which stages run               |
| Images                  | rebuilt per environment, only changed services, tags `<env>-<short sha>` (plus the moving `<env>` tag, as in the company file); Docker Hub |
| Failed build            | nothing changes in Git, so the environment keeps its previous images                                                                       |
| Deployment              | Jenkins never touches the cluster's apps; it commits new tags, Argo CD deploys                                                             |
| Routing and TLS         | Ingress rules on Traefik, TLS at Traefik (Let's Encrypt once there is a domain)                                                            |
| Data                    | a persistent volume (PVC) for everything that keeps data, `Retain` policy, plus backups                                                    |
| Observability           | Grafana + one small Prometheus; alerts to Telegram                                                                                         |
| Domain                  | none yet: `*.localhost` on the laptop, `sslip.io` names on the VPS until a domain exists (section 7)                                       |

---

## 1. Why one multistage Jenkinsfile

Yes, one Jenkinsfile is the better fit, and it's what the company file already does. Jenkins' **multibranch** job
runs the same Jenkinsfile separately for each branch, so `qa` and `main` still get their own pipeline runs, history
and status. Inside the file, stages that only belong to prod have `when { branch 'main' }`. One file means the
change detection, build and GitOps update are written once.

| Stage (company names kept)        | `qa`                                                       | `main` (prod)                                                                         |
| --------------------------------- | ---------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| 1. Validate Branch & Target       | yes                                                        | yes                                                                                   |
| 2. Test & Validate                | light: lint, types, format, Ruff, i18n, unit + smoke tests | comprehensive: full backend suite, migration test, coverage floor, Postman collection |
| 3. Security Scan                  | fast: Gitleaks, Semgrep, pnpm audit, pip-audit             | full: the same plus Bandit, Gitleaks on all history, SBOM                             |
| 4. Build & Push Images (Parallel) | changed services, `qa-<sha>`                               | changed services, `prod-<sha>`                                                        |
| 5. Approval                       | no                                                         | **yes**: release approvers only, shows commit, services, test summary                 |
| 6. Backup                         | no                                                         | yes: prod database and uploads, before anything changes                               |
| 7. Update ArgoCD Manifests        | `overlays/qa`                                              | `overlays/prod`                                                                       |
| 8. Verify Rollout & Smoke Test    | yes                                                        | yes                                                                                   |

**What I keep from the company file:** the header layout, `ALLOWED_BRANCHES`, the service list, the `options`, the
four parameters (`SERVICE_TARGET`, `CUSTOM_SERVICES`, `RUN_TESTS`, `UPDATE_ARGOCD`), the banner, change detection
against the last successful build, parallel per-service build stages, registry login/logout in `try/finally`, the
commit-SHA tag plus the moving branch tag, the GitOps update, and the `post` section.

**Where I change it, and why:**

| Company file                        | eagleup                                        | Why                                                          |
| ----------------------------------- | ---------------------------------------------- | ------------------------------------------------------------ |
| Test stage commented out            | on, always on `main`                           | prod must not ship untested images                           |
| `RUN_TESTS` can skip tests anywhere | can skip only on `qa`                          | same reason                                                  |
| one `docker/service.Dockerfile`     | a map of service → Dockerfile and build folder | eagleup has one Dockerfile per app                           |
| "no changes" builds everything      | builds nothing                                 | a docs commit shouldn't redeploy everything                  |
| Node-only smoke test (`main.js`)    | each image's own health check                  | eagleup has Python, nginx and Node images                    |
| no image scan                       | Trivy before push                              | don't publish known-vulnerable images                        |
| `sed` on `newTag`                   | `kustomize edit set image`                     | `sed` breaks a file with more than one image                 |
| missing overlay = warning           | missing overlay = failure                      | otherwise a green build deploys nothing                      |
| `git push` once                     | rebase and retry                               | two runs can push at the same time                           |
| token in the clone URL              | Git credential helper                          | keeps the token out of `.git/config` and logs                |
| `latest` on prod                    | no `latest`                                    | every deployment names exactly what it runs                  |
| `docker build` on the agent         | BuildKit in an agent pod                       | Kubernetes nodes have containerd, not Docker                 |
| Harbor                              | Docker Hub                                     | your decision; the registry is one variable                  |
| separate GitOps repo                | `infrastructure/kubernetes` in this repo       | your decision to keep infra in `infrastructure/` (section 2) |

---

## 2. Everything under `infrastructure/`

```
infrastructure/
├── docs/
│   ├── ci-cd-kubernetes-plan.md     this plan
│   ├── guide.md / guide.pdf         how it was built and how to run it (written at the end)
│   └── vps-migration.md / .pdf      the step-by-step guide for the VPS day
├── jenkins/
│   ├── Jenkinsfile                  the one multistage pipeline (company format)
│   ├── pipeline/                    small helpers the Jenkinsfile loads (service map, change detection)
│   ├── helm-values.yaml             Jenkins in the cluster
│   └── (compose.yml, casc/ ...)     today's local Jenkins, kept until the new one works
├── kubernetes/
│   ├── cluster/
│   │   ├── kind-config.yaml         the 2-node local cluster
│   │   └── kubeadm/                 the VPS steps as scripts, based on the company guide
│   ├── argocd/                      root app, projects, ApplicationSets for qa and prod
│   ├── platform/                    Helm values: argocd, jenkins, vault, minio, traefik, grafana, prometheus
│   ├── envs/
│   │   ├── qa/                      namespace, quotas, network policies, Ingress, config references
│   │   └── prod/
│   └── services/                    the company layout: services/<service>/overlays/<env>
│       ├── web/          base/  overlays/qa/  overlays/prod/
│       ├── admin/  space/  live/  api/  worker/  beat-worker/  migrator/  telegram-bot-api/
│       └── plane-db/  plane-redis/  plane-mq/  plane-minio/
├── docker/                          today's Dockerfiles and compose files (unchanged)
└── vault/                           today's Vault, plus the new policies for qa, prod and CI
```

**How Argo CD and Jenkins use it (this replaces the separate GitOps repo):**

- The QA apps in Argo CD watch the **`qa` branch**, folder `infrastructure/kubernetes/...overlays/qa`.
- The prod apps watch the **`main` branch**, folder `...overlays/prod`.
- After a successful build, Jenkins commits the new tags to the **same branch** it built, with `[skip ci]`, and the
  pipeline ignores its own commits so it doesn't loop.
- So code and manifests move through the branches together, as in the Approach 1 picture you sent. The QA and prod
  overlays are different files, so merging `qa` into `main` (or `main` back into `qa`) never mixes their tags.
- Jenkins needs permission to push to the protected `qa` and `main` branches. In GitLab that is one exception on
  the protection rule for the Jenkins user. Developers still can't push there directly.
- The cost: Jenkins' tag commits appear in the app's history. They're small and clearly labelled.

---

## 3. The cluster

### On the VPS (kubeadm, from the company guide)

| Node   | Role                                                             | Suggested size (estimate)     |
| ------ | ---------------------------------------------------------------- | ----------------------------- |
| master | control plane + platform tools (`argocd`, `jenkins`, `platform`) | 4 vCPU, 16 GB RAM, 100 GB SSD |
| worker | `qa` and `prod` workloads, Jenkins build pods                    | 8 vCPU, 32 GB RAM, 250 GB SSD |

Steps 1 to 7 of the company guide unchanged (hostnames, hosts file, swap, kernel modules, sysctl, containerd with
`SystemdCgroup = true`), then:

- Kubernetes packages: a **currently supported** minor version (the guide's v1.29 is out of support).
- `kubeadm init --control-plane-endpoint "<dns name or master IP>:6443" --upload-certs
--pod-network-cidr=192.168.0.0/16`. A DNS name for the endpoint lets us add the company's HAProxy and more masters
  later without rebuilding.
- Calico from a pinned version (the guide's URL is outdated).
- Join the worker. No HAProxy and no extra masters with 2 VPS.
- Remove the control-plane taint so the master also runs the platform tools; label nodes so `qa`/`prod` go to the
  worker.
- Firewall (the guide's `firewall-cmd`): 6443 only from the nodes and the admin; 80/443 open; everything else closed.

### Load balancer

Plain VPS have no cloud load balancer, so something on the nodes must receive traffic on ports 80 and 443:

| Option                                                   | How                                                              | Fits when                                                 |
| -------------------------------------------------------- | ---------------------------------------------------------------- | --------------------------------------------------------- |
| **Traefik on the worker's ports 80/443 (`hostNetwork`)** | Traefik runs on the worker and listens directly on its public IP | **2 VPS, one public IP each: recommended**                |
| MetalLB                                                  | gives a Service an extra IP the provider routes to the nodes     | the VPS provider gives extra IPs (often not on plain VPS) |
| An HAProxy in front (company guide)                      | a separate machine balancing across nodes                        | 3+ nodes, a third VPS available                           |

DNS (or the `sslip.io` name) points at the worker's IP. Locally, kind maps the worker's ports 80/443 to the laptop.

### Storage

| Option                           | What it does                            | Fits when                                                                         |
| -------------------------------- | --------------------------------------- | --------------------------------------------------------------------------------- |
| **local-path-provisioner**       | each PVC is a folder on the node's disk | **2 nodes, lightweight: recommended now**. kind uses the same one, so local = VPS |
| Longhorn                         | copies each volume to several nodes     | 3+ nodes; with 2 it can't keep a safe copy when one is down                       |
| A provider's block storage / NFS | storage outside the nodes               | if the VPS provider offers it                                                     |

With local-path, a volume lives on one node's disk. Stateful services are pinned to the worker, every PVC uses
`reclaimPolicy: Retain`, Argo CD never prunes PVCs, and the backups in section 6 are what protect against losing the
disk.

| PVC                                                                  | Namespace                 |
| -------------------------------------------------------------------- | ------------------------- |
| Postgres, Redis, RabbitMQ, uploads MinIO, telegram-bot-api (if used) | `qa` and `prod`, one each |
| Vault, platform MinIO (backups), Prometheus, Grafana                 | `platform`                |
| Jenkins home                                                         | `jenkins`                 |

### On this laptop (kind)

A 2-node kind cluster (control plane + worker) with ports 80/443 mapped, kind's built-in local-path storage, and
the same Helm values and manifests. Instead of GitLab, Argo CD and Jenkins read from a small Git server inside the
cluster holding a copy of this repo, so nothing is pushed to GitLab before you say so. On VPS day that address
changes to the GitLab URL.

---

## 4. Images and change detection

| Image (Docker Hub, private) | Built from                                                            | Used by                                      |
| --------------------------- | --------------------------------------------------------------------- | -------------------------------------------- |
| `eagleup-web`               | `infrastructure/docker/web/Dockerfile`, repo root                     | web                                          |
| `eagleup-admin`             | `infrastructure/docker/admin/Dockerfile`, repo root                   | admin                                        |
| `eagleup-space`             | `infrastructure/docker/space/Dockerfile`, repo root                   | space                                        |
| `eagleup-live`              | `infrastructure/docker/live/Dockerfile`, repo root                    | live                                         |
| `eagleup-api`               | `apps/api/Dockerfile.api`, `apps/api`                                 | api, worker, beat-worker, migrator           |
| `eagleup-telegram-bot-api`  | `infrastructure/docker/telegram-bot-api/`                             | telegram-bot-api                             |
| third-party, pinned         | Postgres 15.7, Valkey 7.2.11, RabbitMQ 3.13.6, MinIO (version to pin) | plane-db, plane-redis, plane-mq, plane-minio |

| Changed path                                                                                   | Rebuilds                                   |
| ---------------------------------------------------------------------------------------------- | ------------------------------------------ |
| `apps/web/`, `apps/admin/`, `apps/space/`, `apps/live/`                                        | that app                                   |
| `apps/api/`, `seed/`                                                                           | api (worker, beat-worker, migrator follow) |
| `packages/`, `patches/`, `package.json`, `pnpm-lock.yaml`, `pnpm-workspace.yaml`, `turbo.json` | web, admin, space, live                    |
| `infrastructure/docker/<service>/`                                                             | that service                               |
| anything else, and Jenkins' own tag commits                                                    | nothing                                    |

Tags: `eagleup-api:qa-5f15cba3` (what gets deployed) and `eagleup-api:qa` (moving, as in the company file). No
`latest`. Old tags: a cleanup keeps the last 10 per environment.

---

## 5. Routing (Caddy's rules as Ingress rules on Traefik)

| Path                             | Goes to                                      |
| -------------------------------- | -------------------------------------------- |
| `/api/*`, `/auth/*`, `/static/*` | api:8000 (upload size limit kept)            |
| `/spaces`, `/spaces/*`           | space:3000 (redirect `/spaces` → `/spaces/`) |
| `/super-admin`, `/super-admin/*` | admin:3000 (redirect to trailing slash)      |
| `/god-mode/*`                    | redirect to `/super-admin/*`                 |
| `/live/*`                        | live:3000 (websockets)                       |
| `/<bucket>`, `/<bucket>/*`       | plane-minio:9000                             |
| `/*`                             | web:3000                                     |

Plus Caddy's security headers and an `X-Request-ID` as Traefik middlewares. Caddy stays in the Docker Compose stack
for local development only.

---

## 6. Security, reliability, monitoring

- **Vault** in `platform`, paths `secret/eagleup/qa/*`, `secret/eagleup/prod/*`, `secret/eagleup/ci/*`. Pods get
  secrets through the Vault Secrets Operator with Kubernetes auth: `qa` reads only qa, `prod` only prod, Jenkins
  only ci. Vault is sealed after a reboot until unsealed (procedure in the guide).
- **RBAC:** the Jenkins service account can only create build pods in `jenkins`; it has no rights in `qa` or `prod`.
  Argo CD projects limit QA apps to `qa` and prod apps to `prod`.
- **NetworkPolicies:** default deny in `qa`/`prod`; Traefik → apps → data services; no QA ↔ prod traffic.
- **Quotas and limits** so QA and builds can't starve prod.
- **Pods:** non-root where possible, no privilege escalation, probes from the existing health checks; `beat-worker`
  1 replica; `migrator` a Job that runs before the new api.
- **Backups:** nightly database dumps and uploads copies to the platform MinIO, plus the prod pipeline's pre-release
  backup; copied off the VPS once a target exists; restore tested on QA.
- **Monitoring:** Grafana + Prometheus; dashboards per environment; alerts to Telegram (pod crash loops, service down,
  disk over 80%, backup failed). Logs via `kubectl logs` and Argo CD.

---

## 7. Without a domain

| Where              | QA                            | PROD                       | TLS                                                        |
| ------------------ | ----------------------------- | -------------------------- | ---------------------------------------------------------- |
| Laptop (kind)      | `http://qa.eagleup.localhost` | `http://eagleup.localhost` | self-signed (browsers resolve `*.localhost` to the laptop) |
| VPS, no domain yet | `qa.<worker-ip>.sslip.io`     | `<worker-ip>.sslip.io`     | Let's Encrypt works on these names                         |
| VPS, real domain   | `qa.<domain>`                 | `<domain>`                 | Let's Encrypt                                              |

`sslip.io` is a free public DNS service that turns a name like `203-0-113-5.sslip.io` into that IP, so we get real
names and certificates before buying a domain. Changing to a real domain is two hostnames in `envs/qa` and
`envs/prod`.

---

## 8. Implementation run (after your okay)

**Keeping the PC awake.** I checked: this laptop lets me block sleep, idle suspend and the lid switch without a
password (`systemd-inhibit --what=sleep:idle:handle-lid-switch`), and it is on AC power. When you give the okay, the
first thing I start is that block, held until the work is done. Closing the lid will then not suspend it. Keep it
plugged in and online; if the Claude app or the session is closed, the work stops.

**What gets installed on the laptop** (from the projects' official releases, pinned versions): `kind`, `helm`,
the `argocd` CLI, `kustomize`, `kubeconform`. `kubectl` is already there.

**Order of work**, each step checked before the next:

1. Repo prep: create the `qa` branch locally from `main`; pin MinIO; image labels.
2. kind cluster (2 nodes, ports 80/443); the in-cluster Git server with this repo.
3. Argo CD (Helm), then the platform through Argo CD: Traefik, Vault + operator, MinIO, Grafana + Prometheus.
4. Vault paths and policies for qa/prod/ci; proof that `qa` can't read prod secrets.
5. The 14 services as Kustomize bases and qa/prod overlays; Ingress rules; QA up and healthy.
6. Jenkins (Helm) with BuildKit build pods; Docker Hub credentials from Vault.
7. The Jenkinsfile; a full `qa` run: detect, test, build, push to Docker Hub, commit tags, Argo CD deploys, smoke.
8. Merge `qa` into `main` locally; a full prod run including the approval and backup; PROD up and healthy.
9. Grafana dashboards and alerts; backup and restore test; a rollback test.
10. `guide.md` and `vps-migration.md`, both also as **PDF**, in `docs/documentation/ci-cd/`; local commits.

The full run will take many hours (first image builds alone are long on this laptop). If something blocks me while
you're away, I note it, work around it where I safely can, keep going with the rest, and leave a clear status for
you. Your local dev stack keeps running; I'll stop the old Docker Compose Jenkins only if memory runs short.

**Docker Hub:** I need a username and an access token with read/write on the `eagleup-*` repositories. The token
goes straight into the local Vault, never into a file or the chat history beyond the message you send it in.
Creating the six private repositories may need a paid plan.

---

## 9. The PDFs

- **`guide.pdf`**: what was built and why, the architecture, how a change flows from a feature branch to prod,
  daily commands, how to release, roll back, restore a backup, unseal Vault, add a service.
- **`vps-migration.pdf`**: the VPS day, step by step with exact commands: prepare both VPS (company guide steps),
  `kubeadm init` and join, Traefik on the worker, bootstrap Argo CD, point it at GitLab, put the secrets into Vault,
  switch the hostnames, GitLab webhook and protected branches, first QA and prod runs, verification commands. It
  lists every value that differs from the laptop setup.

---

## 10. Still open (none blocks the start)

| Item                  | Status                                                                                              |
| --------------------- | --------------------------------------------------------------------------------------------------- |
| Docker Hub access     | you'll send it with the okay                                                                        |
| Domain                | none yet; `sslip.io` on the VPS                                                                     |
| Release approvers     | until set, any Jenkins admin can approve                                                            |
| VPS operating system  | the company guide uses RHEL-family (`dnf`); the migration guide follows that, with notes for Ubuntu |
| Off-VPS backup target | until set, backups stay in the platform MinIO                                                       |

## 11. Main risks

- 2 nodes, no high availability: losing the worker takes QA and prod down; losing the master freezes changes.
- Local-path storage ties data to one disk: backups and the restore test are what protect it.
- Prod images are separate builds from QA's; the comprehensive tests on `main` cover that.
- Jenkins tag commits live in the app history and need a protected-branch exception for the Jenkins user.
- The company guide contains real `kubeadm join` tokens at the bottom; whoever owns it should remove them.
