# EagleUp CI/CD, GitOps and Kubernetes: the guide

What was built, how a change travels from a developer's laptop to production, and how to run, release, roll back
and restore it. Everything lives in `infrastructure/` in the eagleup repository; these documents are in `docs/documentation/ci-cd/`. For moving it to the 2 VPS, see
`vps-migration.md`; for the decisions behind it, `ci-cd-kubernetes-plan.md`.

---

## 1. The picture

```
 developer ── feature/* ──MR──► qa ──MR──► main
                               │            │
                     Jenkins (multibranch, one Jenkinsfile)
                               │            │
             light checks, build changed     full checks, build changed,
             images, push qa-<sha>           approval, push prod-<sha>
                               │            │
                     commit new tags to the same branch [skip ci]
                               │            │
                            Argo CD watches qa / main
                               ▼            ▼
   ┌─────────────────────────── Kubernetes ──────────────────────────────┐
   │  master: argocd · platform (Vault, MinIO, Grafana, Prometheus) ·      │
   │          jenkins controller                                            │
   │  worker: qa (14 services) · prod (14 services) · Traefik :80/:443 ·   │
   │          Jenkins builder and build pods                               │
   └───────────────────────────────────────────────────────────────────────┘
          Docker Hub (santos44/eagleup, private) ◄── images ──► the nodes
```

| Piece                | Where                               | Role                                                                                                   |
| -------------------- | ----------------------------------- | ------------------------------------------------------------------------------------------------------ |
| GitLab               | outside                             | code, merge requests, the `qa` and `main` branches; Argo CD and Jenkins use a project token from Vault |
| Jenkins              | namespace `jenkins`                 | runs `infrastructure/jenkins/Jenkinsfile` per branch; builds, tests, pushes, commits tags              |
| Docker builder       | namespace `jenkins`                 | one Docker daemon with a persistent cache; the build pods use it                                       |
| Docker Hub           | outside                             | `santos44/eagleup`, one private repository, tag `<service>-<env>-<sha>`                                |
| Argo CD              | namespace `argocd`                  | deploys the services from Git (`services/*/overlays`); nothing else                                    |
| Vault + operator     | namespace `platform`                | every secret; each namespace reads only its own                                                        |
| Traefik              | namespace `platform`, on the worker | the routes and TLS, on the worker's ports 80/443                                                       |
| MinIO                | namespace `platform`                | backups (bucket `backups`)                                                                             |
| Prometheus + Grafana | namespace `platform`                | numbers, dashboard, alerts (shown in Grafana; Telegram once a bot token is set)                        |
| QA / prod            | namespaces `qa`, `prod`             | the 14 services each, with their own data                                                              |

Five namespaces. Jenkins has its own because it runs build pods from merge-request code, and anything that can start
pods in a namespace can read the secrets there.

---

## 2. The repository layout

```
infrastructure/
├── jenkins/
│   ├── Jenkinsfile       the one multistage pipeline (company format)
│   ├── agent-pod.yaml    the pod each run gets
│   ├── controller/       Jenkins image with its plugins (pinned)
│   └── agent/            build agent image (git, Docker CLI, kubectl)
├── kubernetes/
│   ├── cluster/          kind config, kubeadm scripts, bootstrap.sh, platform-apply.sh, vault-bootstrap.py,
│   │                     platform-access.py, local-git-server.py
│   ├── argocd/           root app, projects, apps/ (the service ApplicationSets, settings.yaml)
│   ├── platform/         base/ (namespaces, storage class, MinIO, builder), secrets/ (Vault access), charts.conf
│   │                     (Helm charts and versions) and values/ (Helm values)
│   ├── envs/             base/ + qa/ + prod/: Vault secrets, config, network policies, quotas, Ingress, backups
│   └── services/         <service>/base and <service>/overlays/{qa,prod}: the company layout
├── docker/               Dockerfiles and the Docker Compose stacks (local development, unchanged)
└── vault/                the laptop's Vault (local development, unchanged)
```

---

## 3. How a change reaches production

1. **Feature branch.** Develop and test locally as today (`docs/scripts/run.sh`). Push `feature/<name>` to GitLab:
   Jenkins runs the checks for what changed (no images, nothing deployed).
2. **Merge request into `qa`.** One review and green checks. On merge, the `qa` pipeline:
   - detects which services changed since the last successful `qa` build,
   - runs the light checks for them (secrets, lint, types, backend unit and smoke tests, fast security scans),
   - builds only those images, scans them with Trivy, smoke-tests them, pushes `<service>-qa-<sha>`,
   - commits the new tags to `services/<service>/overlays/qa` on `qa`,
   - waits until Argo CD shows them Synced and Healthy, and checks QA through the Ingress.
3. **Manual testing on QA.** People test at the QA URL.
4. **Merge request `qa` → `main`.** Approved by the release approvers. On merge, the `main` pipeline:
   - runs the full suite (all backend tests with the coverage floor, full security scans, SBOM),
   - builds the changed services from `main`, pushes `<service>-prod-<sha>`,
   - **stops for approval** ("Release to production", release approvers only, 24 hours),
   - commits the tags to the prod overlays; Argo CD backs up the database, runs the migrations, rolls out,
   - waits until healthy and checks prod.

If any step fails, nothing is committed: the environment keeps its current images. If a new image fails in the
cluster, Kubernetes keeps the old pods serving (rolling update, readiness probes).

**Hotfix:** branch `hotfix/<name>` from `main`, merge request into `main` (the prod pipeline runs as usual), then
merge `main` back into `qa`.

### Which services a change rebuilds

| Changed                                                                 | Rebuilt                 | Redeployed                                                    |
| ----------------------------------------------------------------------- | ----------------------- | ------------------------------------------------------------- |
| `apps/api/`, `seed/`                                                    | api image               | api (with its backup and migration jobs), worker, beat-worker |
| `apps/web/`, `apps/admin/`, `apps/space/`, `apps/live/`                 | that app                | that app                                                      |
| `packages/`, `patches/`, `package.json`, `pnpm-lock.yaml`, `turbo.json` | web, admin, space, live | the same                                                      |
| `infrastructure/docker/<service>/`                                      | that service            | that service                                                  |
| anything else                                                           | nothing                 | nothing                                                       |

The first build of a branch builds everything. **Build with Parameters** offers `SERVICE_TARGET`
(`changed`/`all`/`custom`), `CUSTOM_SERVICES`, `RUN_TESTS` (only `qa` can skip) and `UPDATE_ARGOCD`.

---

## 4. Daily commands (laptop)

```bash
# start everything (cluster, Argo CD, Vault, the platform); safe to repeat
GITLAB_TOKEN=<read token, first time only> infrastructure/kubernetes/cluster/bootstrap.sh local

# after a reboot: the kind nodes restart with Docker; Vault comes back sealed
python3 infrastructure/kubernetes/cluster/vault-bootstrap.py --unseal

# start a pipeline run by hand, see it, approve a prod release
infrastructure/kubernetes/cluster/jenkins-run.sh qa "SERVICE_TARGET=changed&RUN_TESTS=true"
infrastructure/kubernetes/cluster/jenkins-run.sh qa status
infrastructure/kubernetes/cluster/jenkins-run.sh main approve

# see everything
kubectl -n argocd get applications
kubectl -n qa get pods
```

| UI      | Address                                                                   | Login                                                                                                           |
| ------- | ------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| QA      | http://qa.eagleup.localhost                                               | the app's own (create the first admin at `/super-admin/`)                                                       |
| Prod    | http://eagleup.localhost                                                  | the app's own                                                                                                   |
| Argo CD | http://argocd.eagleup.localhost                                           | `admin`, `kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' \| base64 -d` |
| Jenkins | http://jenkins.eagleup.localhost                                          | Vault `secret/eagleup/ci/jenkins-admin`                                                                         |
| Grafana | http://grafana.eagleup.localhost                                          | Vault `secret/eagleup/platform/grafana`                                                                         |
| Vault   | `kubectl -n platform port-forward svc/vault 8200` → http://127.0.0.1:8200 | root token in `infrastructure/vault/.secrets/cluster-kind-eagleup-init.json`                                    |

`*.localhost` names resolve to the laptop in every browser.

### The platform and the environments (not Argo CD)

Argo CD shows and deploys only the services (`qa-<service>`, `prod-<service>`). The platform tools and the two
environments are applied by hand with `cluster/platform-apply.sh`, from the files on disk:

| Change                                                         | Then run                                          |
| -------------------------------------------------------------- | ------------------------------------------------- |
| `platform/values/<tool>.yaml`, or its version in `charts.conf` | `cluster/platform-apply.sh <tool>` (e.g. traefik) |
| `platform/base/`, `platform/secrets/`                          | `cluster/platform-apply.sh base` / `secrets`      |
| `envs/base/` or `envs/qa/` (on the `qa` branch)                | `cluster/platform-apply.sh qa`                    |
| `envs/base/` or `envs/prod/` (on `main`)                       | `cluster/platform-apply.sh prod`                  |

`--diff` in front of the parts shows what would change without applying it. Nothing is deleted: a resource removed
from Git is deleted by hand.

---

## 5. Secrets (Vault)

| Path                        | What                                                                                     | Read by              |
| --------------------------- | ---------------------------------------------------------------------------------------- | -------------------- |
| `secret/eagleup/qa/app`     | the app's secrets for QA (database, Redis, RabbitMQ, MinIO, keys, Telegram, backup user) | namespace `qa`       |
| `secret/eagleup/prod/app`   | the same for prod, all different                                                         | namespace `prod`     |
| `secret/eagleup/platform/*` | Grafana admin, platform MinIO root                                                       | namespace `platform` |
| `secret/eagleup/ci/*`       | Docker Hub, Git push token, Argo CD read-only token, Jenkins admin                       | namespace `jenkins`  |

`vault-bootstrap.py` created them with random values. To add or change keys, keeping the rest:

```bash
python3 infrastructure/kubernetes/cluster/vault-set.py eagleup/qa/app eagleup/prod/app KEY=value
```

(Run it yourself: Claude's safety rules don't let it write secrets into Vault.) To change one: edit it in Vault; the operator updates the
Kubernetes Secret within a minute and restarts the api, worker, beat-worker and live. Changing a database, Redis,
RabbitMQ or MinIO password also needs the change in that service (they read their password only when first created):
change it there first, then in Vault.

---

## 6. Release, roll back

- **Release:** merge `qa` into `main`, then in Jenkins → EagleUp → `main` → the waiting run → **Release to
  production**.
- **Roll back one service:** Argo CD → `prod-<service>` → History and rollback → pick the previous revision. Then
  revert the tag commit on `main` (`git revert <commit>`), or Argo CD's self-heal puts the new version back.
- **Roll back a whole release:** `git revert` the Jenkins tag commit(s) on `main` and push: Argo CD deploys the
  previous tags.
- **If the release ran a migration that the old version can't work with:** restore the pre-release backup (next
  section), then roll back. Migrations should add first and remove a release later, so this stays rare.

---

## 7. Backups and restore

- **Nightly** at 01:30 (Addis Ababa): `nightly-backup` CronJob in `qa` and `prod`.
- **Before every release:** when a new api version syncs, Argo CD first runs `pre-release-backup`, then the `migrator`
  job (both PreSync hooks of the api app), and only then rolls out the new pods; a failed backup stops the
  release.
- Each backup is the database dump (`db.dump`, pg_dump custom format) and a copy of the uploads bucket, in the
  platform MinIO: `backups/<env>/<nightly|pre-release>/<timestamp>/`.
- Copy the bucket off the server regularly: a backup on the same disk doesn't survive losing that disk.

**Restore** (example: prod, from a given backup):

```bash
ENV=prod STAMP=<timestamp> KIND=pre-release
# 1. stop the writers
kubectl -n $ENV scale deploy api worker beat-worker live --replicas=0
# 2. fetch the dump into the database pod and restore it
kubectl -n platform exec minio-0 -- sh -c "MC_CONFIG_DIR=/tmp/mc mc alias set l http://127.0.0.1:9000 \$MINIO_ROOT_USER \$MINIO_ROOT_PASSWORD >/dev/null && mc cat l/backups/$ENV/$KIND/$STAMP/db.dump" \
  | kubectl -n $ENV exec -i plane-db-0 -- sh -c 'pg_restore --clean --if-exists -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
# 3. start again (prod runs 2 api pods, QA 1; Argo CD leaves replica counts to you, so it doesn't undo step 1)
kubectl -n $ENV scale deploy api --replicas=$([ $ENV = prod ] && echo 2 || echo 1)
kubectl -n $ENV scale deploy worker beat-worker live --replicas=1
```

The uploads copy is restored the same way with `mc mirror` from `backups/$ENV/$KIND/$STAMP/uploads` to the
environment's `plane-minio`.

---

## 8. Monitoring

Grafana → Dashboards → EagleUp → **EagleUp overview** (choose qa or prod): pods not ready, restarts, the versions
running, CPU and memory per pod, disk per node, volume usage.

Alerts (Grafana alerting, folder EagleUp): a pod restarting more than 3 times in 15 minutes, a service with
unavailable pods for 10 minutes, a disk over 80%, a failed backup. They go to Telegram once
`TELEGRAM_ALERT_BOT_TOKEN` and `TELEGRAM_ALERT_CHAT_ID` are in Vault (`secret/eagleup/platform/grafana`).

Logs: `kubectl -n <env> logs deploy/<service>` or Argo CD → the app → the pod → Logs.

---

## 9. Security in short

- Secrets only in Vault; nothing secret in Git, images or logs. Jenkins' tokens reach it from Vault.
- Jenkins can't touch `qa` or `prod`: it has no Kubernetes rights there. Only Argo CD deploys the services, from Git; the environments are applied by an admin (`platform-apply.sh`).
- Argo CD projects keep QA apps in `qa` and prod apps in `prod`. Prod never deletes resources on its own.
- Network policies: nothing reaches a QA or prod pod except its own namespace, Traefik and Prometheus; QA and prod
  can't reach each other. The builder answers only build pods. MinIO only backup jobs.
- App pods run as non-root, without privilege escalation, with all capabilities dropped.
- The Docker builder is privileged (Docker needs it): it lives alone in `jenkins`, on the worker, behind a network
  policy. Rootless BuildKit is the stricter replacement once the checks stop needing `docker run`.
- Volumes are `Retain`: deleting a claim never deletes data.

---

## 10. Adding a service

1. Its Dockerfile under `infrastructure/docker/<name>/`.
2. `infrastructure/kubernetes/services/<name>/base` (Deployment, Service, kustomization) and `overlays/qa`,
   `overlays/prod` with an `images:` entry `eagleup-<name>`. The ApplicationSets pick it up by themselves.
3. An entry in `SERVICES` and `ALL_SERVICES` in the Jenkinsfile.
4. A route in `envs/base/ingress.yaml` if it is reached from outside, then `cluster/platform-apply.sh qa` (and `prod`).

---

## 11. Troubleshooting

| Symptom                                                      | Look                                           | Usual cause                                                                                                                       |
| ------------------------------------------------------------ | ---------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Pods `CreateContainerConfigError`                            | `kubectl -n qa describe pod …`                 | `eagleup-secrets` missing: Vault sealed or the operator can't sign in (`kubectl -n qa describe vaultstaticsecret`)                |
| `ImagePullBackOff`                                           | `kubectl -n qa describe pod …`                 | tag not pushed, or `dockerhub-pull` missing                                                                                       |
| App `OutOfSync` forever                                      | Argo CD → app → diff                           | someone changed the cluster by hand (self-heal reverts it) or the overlay doesn't render                                          |
| Jenkins run waits for an agent                               | Jenkins → Nodes, `kubectl -n jenkins get pods` | builder not ready, or the agent image can't be pulled                                                                             |
| Everything unavailable after a reboot                        | `kubectl -n platform get pod vault-0`          | Vault sealed: unseal it                                                                                                           |
| `api` not ready after a release                              | `kubectl -n prod logs deploy/api`              | it waits for migrations: `kubectl -n prod logs job/migrator`                                                                      |
| Jenkins won't start: `ConfiguratorConflictException`         | `kubectl -n jenkins logs jenkins-0`            | a configuration file removed from the Helm values is still on Jenkins' volume (`/var/jenkins_home/casc_configs`): delete it there |
| Image pulls never finish, `DeadlineExceeded` (slow internet) | `kubectl describe pod …`                       | the node gives up on slow downloads: `cluster/preload-images.sh` pulls with Docker on the laptop and copies the images in         |

## | StatefulSet pod stays on an old, broken image | `kubectl -n <env> get sts <name> -o jsonpath='{.spec.template.spec.containers[0].image}'` vs the pod | Kubernetes doesn't replace a StatefulSet pod that never became ready: `kubectl -n <env> delete pod <name>-0` |

## 12. Telegram Bot API server

Each environment runs its own `telegram-bot-api` (a StatefulSet with a volume), built by the pipeline like the other
images. The api and workers send through it (`TELEGRAM_API_BASE_URL=http://telegram-bot-api:8081` in
`envs/base/config.yaml`). It needs the Telegram app's `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` (from
https://my.telegram.org) in Vault, `secret/eagleup/<env>/app`; the bot token itself stays in the app's settings.

---

## 13. Open items (follow-ups)

| Item                                                       | Why                                                                | Where                                                                                                                   |
| ---------------------------------------------------------- | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------- | ---------------- |
| Upgrade toml, zod, body-parser, fast-uri, qs, deepmerge    | 11 advisories (5 high) found on 2026-10-28; accepted temporarily   | delete the exceptions in `pnpm-workspace.yaml` (auditConfig) and `security/config/trivyignore.yaml` (expire 2026-11-11) |
| Prune dev dependencies from the space/live runtime images  | they copy the whole monorepo `node_modules`                        | `infrastructure/docker/space                                                                                            | live/Dockerfile` |
| Grafana alerts to Telegram                                 | needs a bot token and chat id in `secret/eagleup/platform/grafana` | `platform/values/grafana.yaml`                                                                                          |
| Rootless BuildKit instead of the privileged Docker builder | stricter; needs the checks to stop using `docker run`              | `platform/base/jenkins-builder.yaml`                                                                                    |
| Rotate the Docker Hub token and the Telegram api_hash      | they were shared in chat                                           | Docker Hub, my.telegram.org, then `vault-set.py`                                                                        |
| Grafana Helm chart moved                                   | `grafana/grafana` chart is marked deprecated upstream              | `platform/charts.conf`                                                                                                  |

---

## 14. Verified on the laptop cluster (2026-10-28)

| Test                                       | Result                                                                                                                                                                                                                                                                                  |
| ------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| QA pipeline, all light checks on (run #33) | green: Gitleaks, Ruff, 855 backend tests, web format/lint/types/translations, Semgrep 0 findings, pnpm/pip audits; 6 images built, Trivy-scanned, pushed; QA tags committed to GitLab; Argo CD synced; smoke 200 on `/`, `/spaces/`, `/super-admin/`, `/live/health`, `/api/instances/` |
| Prod pipeline, full suite                  | 2,066 backend tests passed with the coverage floor; full scans                                                                                                                                                                                                                          |
| Release order                              | each new api version: pre-release backup → migrations → rolling update, old pods serving until new ones are ready                                                                                                                                                                       |
| Rollback                                   | `git revert` of QA's release commit: Argo CD put the previous images back within minutes, site kept answering; re-applied the same way                                                                                                                                                  |
| Restore                                    | changed data in QA, restored the pre-release dump from MinIO with the commands in §7: data back, app healthy                                                                                                                                                                            |
| Vault isolation                            | QA's service account signing in as `eagleup-prod`: "namespace not authorized"                                                                                                                                                                                                           |
| Backups                                    | nightly CronJob and pre-release hook both write to the platform MinIO (`backups/qa/...`)                                                                                                                                                                                                |
| Monitoring                                 | Grafana up with the EagleUp overview dashboard and 4 alert rules; Prometheus scraping                                                                                                                                                                                                   |
