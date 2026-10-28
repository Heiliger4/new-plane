# Handover: EagleUp CI/CD on Kubernetes (where it stands, what's left, how to resume)

Written 2026-10-28 ~06:50 (Addis Ababa ~09:50) so a new session can pick up without re-deriving anything.
Read this first, then `ci-cd-kubernetes-plan.md` (the agreed design) and `guide.md` (how it works).

## Ground rules from KP (still in force)

- Work only on **eagleup** (`~/Documents/eagleup`). Don't touch plane-custom until KP says so.
- **Commit locally freely. Don't push to GitLab `main`** except as part of the release flow below. KP has
  allowed GitLab now (the `qa` branch is already pushed); still don't push anything unrelated.
- Decide as a senior DevOps engineer; tell KP the decision in plain words.
- **KP approved me (Claude) clicking "Release to production" for the local prod run.** The gate stays for the VPS.
- The PC must not sleep: the user service `eagleup-keep-awake` blocks sleep and the lid switch
  (`systemctl --user status eagleup-keep-awake`; stop it with `systemctl --user stop eagleup-keep-awake` at the end).
- Claude can't write secrets into Vault (blocked by its safety rules): KP runs `cluster/vault-set.py` himself.

## Branches and where things live

- Local work branch: **`feature/k8s-cicd`** (≈35 commits on top of `main` 5f15cba). It has everything.
- **Local Git server** (stand-in for GitLab, used by Argo CD and Jenkins today):
  `python3 infrastructure/kubernetes/cluster/local-git-server.py` → `http://172.24.0.1:9418/eagleup.git`,
  branches `qa` and `main`. Push to it with `git -c http.postBuffer=1073741824 push http://172.24.0.1:9418/eagleup.git HEAD:qa`.
  Jenkins commits image tags back to it (author `ci@eagleup.local`), so **fetch + rebase before pushing**:
  `git fetch http://172.24.0.1:9418/eagleup.git qa && git rebase FETCH_HEAD`.
- **GitLab** (`origin`): branch `qa` pushed at commit 4443252. GitLab `main` untouched (5f15cba).
- Docker Hub: one **private** repo `santos44/eagleup`, tags `<service>-<env>-<sha8>` (free plan = 1 private repo;
  KP allowed public, I kept private and told him).

## Final state 2026-10-28 ~09:15

**Everything in the plan is built and working.** Prod run `main` #11 finished SUCCESS: full suite, all scans, 6 prod
images, approval (by Claude, as KP allowed), backup → migrations → rollout, smoke tests 200 on http://eagleup.localhost.
QA run #33 green. GitLab `qa` contains `main` (back-merged after the release), so `qa` → `main` fast-forwards again.
Remaining for KP: the follow-ups in guide.md §13, rotating the three tokens shared in chat, and (later) the VPS day
(vps-migration.md). The keep-awake service can be stopped: `systemctl --user stop eagleup-keep-awake`.

## Update 2026-10-28 ~09:00 (supersedes the "In progress" and "Left to do" lists below where they differ)

- **GitLab is live**: Argo CD (all apps) and Jenkins read `https://gitlab.com/pauloskidus48/eagleup.git` with the
  project token `eagleup-ci` from Vault (`secret/eagleup/ci/git`, KP put it there). The local Git server is stopped.
  GitLab `qa` and `main` were fast-forwarded to the work. Work locally on `feature/k8s-cicd`, push to GitLab `qa`
  (`git fetch origin qa && git rebase origin/qa` first: Jenkins pushes tag commits), promote by fast-forwarding `main`.
- **QA run #33: first fully green run** (all checks, 6 images, tags, Argo CD, smoke 200s).
- **Prod run `main` #10** passed the full suite (2,066 tests) but failed on a PyPI timeout + Trivy DS-0002 (fixed);
  **`main` #11** is the real prod run: watch `jenkins-run.sh main status|log`; approve with `jenkins-run.sh main approve`
  (KP approved me doing it). Then check `kubectl -n prod get pods` and http://eagleup.localhost. If
  `telegram-bot-api-0` sits on an old image: `kubectl -n prod delete pod telegram-bot-api-0`.
- **Tests done**: rollback (git revert of a release commit), restore (pre-release dump from MinIO), Vault isolation,
  Grafana (dashboard + 4 alert rules). Results are in guide.md §14.
- **Left**: finish the prod run; then push the local doc/bootstrap commits to GitLab `qa` (and `main` after a green qa);
  `node docs/documentation/ci-cd/build-pdf.mjs` and commit the PDFs; final report to KP; KP should rotate the Docker Hub
  token, the GitLab token and the Telegram api_hash (all three were in chat).

## Done ✓

| Area           | State                                                                                                                                                                                                                                                                                   |
| -------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cluster        | kind `eagleup`, 2 nodes (control-plane = "master", worker), Kubernetes 1.36.1. `kubectl config use-context kind-eagleup`                                                                                                                                                                |
| Argo CD        | installed by Helm (chart 10.11.6), self-managed; root app → `infrastructure/kubernetes/argocd` on `main`. All apps from Git                                                                                                                                                             |
| Platform       | Traefik (hostPort 80/443 on worker), Vault (Raft, unsealed; keys in `infrastructure/vault/.secrets/cluster-kind-eagleup-init.json`), Vault Secrets Operator, MinIO (backups, users backup-qa/backup-prod), Jenkins (controller + agent images, multibranch job `eagleup`), Prometheus ✓ |
| Namespaces     | argocd, jenkins, platform, qa, prod                                                                                                                                                                                                                                                     |
| Services       | 14 as Kustomize `services/<svc>/base` + `overlays/{qa,prod}` (company layout); ApplicationSets make `qa-<svc>` / `prod-<svc>` apps. Migrator + pre-release backup are PreSync hooks of the **api** app                                                                                  |
| QA             | **UP** at http://qa.eagleup.localhost (all smoke URLs 200). Data services non-root. Nightly backup CronJob works; pre-release backup + migrations ran                                                                                                                                   |
| Pipeline       | `infrastructure/jenkins/Jenkinsfile` (company format, multistage). qa = light checks for what changed; main = full suite + approval. Builds on the in-cluster Docker builder; Trivy scan; push; commits tags; waits for Argo; smoke tests                                               |
| Security gates | Gitleaks, Semgrep (0 findings), pnpm audit (11 advisories temporarily ignored in `pnpm-workspace.yaml`), pip-audit clean, Trivy (7 temporary exceptions in `security/config/trivyignore.yaml`, expire 2026-11-11)                                                                       |
| Telegram       | telegram-bot-api built by the pipeline; KP put TELEGRAM_API_ID/HASH in Vault (qa+prod); switched on (replicas 1) and `TELEGRAM_API_BASE_URL` set                                                                                                                                        |
| Docs           | `ci-cd-kubernetes-plan.md`, `guide.md`, `vps-migration.md`, `build-pdf.mjs` (PDFs build fine); kubeadm scripts in `cluster/kubeadm/`                                                                                                                                                    |

## In progress at handover

- **QA run #29** (all checks on): every check passed (855 tests, Semgrep 0), 5/6 images pushed; **telegram-bot-api
  compiling** (C++, first time ~30 min). Then it commits QA tags and deploys. Check:
  `infrastructure/kubernetes/cluster/jenkins-run.sh qa status` and `... qa log | tail -40`.
- Local commits **not yet on the local Git server's `qa`/`main`**: 5e5d4a6 (Argo CD GitLab credentials via VSO,
  `preserveResourcesOnDeletion`) and the handover/helper files. Push them with the next qa change (fetch+rebase first).

## Left to do (in order)

1. **When #29 is green:** push local commits to the local server `qa` (fetch + rebase first). If QA's smoke tests failed,
   look at `kubectl -n qa get pods` and the run log.
2. **Prod run:** fast-forward `main` to `qa` on the local server
   (`git push http://172.24.0.1:9418/eagleup.git <qa sha>:refs/heads/main`). Jenkins starts `main` by itself (full suite,
   ~40 min), then waits at **Approval**: run `infrastructure/kubernetes/cluster/jenkins-run.sh main approve`
   (KP approved). Then it commits prod tags; Argo CD runs backup → migrator → rollout in `prod`.
   Check http://eagleup.localhost and `kubectl -n prod get pods`.
   The first `main` run builds all 6 images (layers cached, telegram reuses its compile).
3. **Grafana:** the fix (no Telegram contact point without a token) reaches the cluster when `main` moves (platform apps
   follow `main`). Check `kubectl -n platform get pods` (grafana Running) and http://grafana.eagleup.localhost
   (login: Vault `secret/eagleup/platform/grafana`; `kubectl -n platform get secret grafana-admin -o jsonpath='{.data.admin-password}' | base64 -d`).
4. **Tests to run and note in guide.md:**
   - restore test: take the latest `backups/qa/...` dump and restore it into QA (guide.md §7 commands); confirm the app works.
   - rollback test: `git revert` the last Jenkins tag commit on `qa`, push, watch Argo CD put the previous image back; then
     revert the revert.
   - Vault isolation proof (vps-migration.md §9 last command): QA's service account can't log in as `eagleup-prod`.
5. **Switch to GitLab** (needs KP at the PC):
   - KP creates GitLab project access token `eagleup-ci` (Developer; read_repository + write_repository), then runs:
     `python3 infrastructure/kubernetes/cluster/vault-bootstrap.py` (adds the `argocd` Vault role) and
     `python3 infrastructure/kubernetes/cluster/vault-set.py eagleup/ci/git GIT_USERNAME=eagleup-ci GIT_TOKEN=<token>`.
   - Then: set `repoURL` to `https://gitlab.com/pauloskidus48/eagleup.git` in `argocd/apps/settings.yaml` and
     `argocd/root.yaml`, `GITOPS_REPO` in `platform/values/jenkins.yaml`; commit; push `qa` and (after the prod release)
     `main` to **both** GitLab and the local server; re-apply root (`bootstrap.sh` step) if needed; check
     `kubectl -n argocd get secret eagleup-repo` exists; restart `jenkins-0` so the job reads GitLab.
   - GitLab `main` currently has the old code; **only fast-forward it to a green `qa`**, never push it otherwise.
   - Then stop the local Git server (KP said it can go): kill `local-git-server.py`, remove it from `bootstrap.sh local`
     only if GitLab is reachable from the cluster.
6. **Final docs:** update `guide.md` (results of the tests above, GitLab in place of the local server),
   `vps-migration.md` (no "local Git server" step if removed), `ci-cd-kubernetes-plan.md` (deviations: Docker Hub single
   repo, migrator inside api app, Docker-in-Docker builder, pnpm/trivy exceptions); then
   `node docs/documentation/ci-cd/build-pdf.mjs` and commit the PDFs.
7. **Report to KP:** what was built, the links, the follow-ups (guide.md §13), and that he should rotate the Docker Hub
   token and the Telegram api_hash (both were in chat). Ask whether to push `feature/k8s-cicd` / merge to GitLab `main`.

## Gotchas learned (don't rediscover them)

- Internet here is slow/unstable. kubelet pulls time out → use `cluster/preload-images.sh` (pulls on the host and loads into
  kind). The builder's images persist on its PVC.
- `rerun` trick: every push to `qa`/`main` makes Jenkins start a run by itself; Jenkins' own tag commits are skipped
  automatically (author `ci@eagleup.local`), runs started by hand always run.
- Hook-only Argo CD apps never sync → hooks live in the api app.
- Changing a Helm chart value that removes a JCasC file leaves the old file on Jenkins' PVC → delete it there.
- Vault init field is `keys_base64` (script normalises it).
- Semgrep `nosemgrep` must sit on the line right above the reported line.
- `docker -H tcp://127.0.0.1:23750` (port-forward to the builder) works for `create/cp/start/wait/logs`, not for `run -i`.
