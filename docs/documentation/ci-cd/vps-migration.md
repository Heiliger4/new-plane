# EagleUp: moving from the laptop to the 2 VPS

The same Git repository, Helm values, manifests and Jenkinsfile run on the laptop (kind) and on the VPS (kubeadm).
This guide is the VPS day, step by step. Everything that differs from the laptop is listed in section 1; nothing
else changes.

Commands marked **[master]**, **[worker]** or **[both]** run on that VPS as root. Commands marked **[admin]** run on
the machine you manage the cluster from (your laptop, with `kubectl`, `helm`, `git`, `python3`).

---

## 1. What changes, and where

| What              | Laptop value                                             | VPS value                                                | File                                                                      |
| ----------------- | -------------------------------------------------------- | -------------------------------------------------------- | ------------------------------------------------------------------------- |
| The cluster       | `kind create cluster`                                    | kubeadm on 2 VPS (section 3)                             | `cluster/kubeadm/*.sh`                                                    |
| Git (Argo CD)     | `https://gitlab.com/pauloskidus48/eagleup.git` (already) | the same                                                 | `kubernetes/argocd/apps/settings.yaml` and `kubernetes/argocd/root.yaml`  |
| Git (Jenkins)     | same                                                     | same GitLab URL                                          | `kubernetes/platform/values/jenkins.yaml` (`GITOPS_REPO`)                 |
| Git credentials   | project token `eagleup-ci` in Vault                      | the same token (or a new one) in the new cluster's Vault | Vault `secret/eagleup/ci/git`; `GITLAB_TOKEN=` for the first bootstrap    |
| QA hostname       | `qa.eagleup.localhost`                                   | `qa.<worker-ip-with-dashes>.sslip.io` or `qa.<domain>`   | `kubernetes/envs/qa/kustomization.yaml`, `QA_HOST` in the Jenkinsfile     |
| Prod hostname     | `eagleup.localhost`                                      | `<worker-ip-with-dashes>.sslip.io` or `<domain>`         | `kubernetes/envs/prod/kustomization.yaml`, `PROD_HOST` in the Jenkinsfile |
| Tool hostnames    | `argocd/jenkins/grafana.eagleup.localhost`               | `argocd.…`, `jenkins.…`, `grafana.…`                     | `platform/values/argocd.yaml`, `jenkins.yaml`, `grafana.yaml`             |
| URLs in the app   | `http://…`                                               | `https://…`                                              | `kubernetes/envs/*/kustomization.yaml` (the ConfigMap patch)              |
| TLS               | none (plain HTTP on the laptop)                          | Let's Encrypt in Traefik                                 | `platform/values/traefik.yaml` (uncomment), `envs/*` (section 7)          |
| Storage           | kind's built-in local-path                               | local-path-provisioner, installed by `bootstrap.sh vps`  | -                                                                         |
| Images            | built on the laptop and loaded into kind                 | pulled from Docker Hub (`santos44/eagleup`)              | -                                                                         |
| Vault unseal keys | file on the laptop                                       | 3 of 5 keys with 3 different people, file deleted        | section 5                                                                 |

`sslip.io` turns a name like `qa.203-0-113-11.sslip.io` into the IP `203.0.113.11`, so the VPS gets real names
and Let's Encrypt certificates before there is a domain. Moving to a real domain later is the hostname rows above.

---

## 2. Before the day

- Two VPS on the same private network if the provider offers one (otherwise their public IPs), RHEL-family
  (Rocky / Alma 9) as in the company guide. Suggested sizes: master 4 vCPU, 16 GB RAM, 100 GB SSD; worker 8 vCPU,
  32 GB RAM, 250 GB SSD.
- In the provider's firewall: from the internet only 22 (from your IP), 80 and 443 (to the worker); 6443 only from
  the two VPS and your IP; everything between the two VPS allowed.
- The GitLab repository pushed with the `qa` and `main` branches (`git push origin qa main`).
- A GitLab project access token for Jenkins with `write_repository`, and a read token for Argo CD
  (`read_repository`).
- The Docker Hub token (a new one: rotate the one shared in chat).

---

## 3. The cluster (kubeadm, from the company guide)

The scripts are the company guide's steps 1 to 14, for one master and one worker, with a supported Kubernetes
version (the guide's v1.29 is out of support) and a pinned Calico.

```bash
# [both] copy the scripts over, then prepare each node (hostname, hosts file, swap, modules, sysctl, containerd,
# kubelet/kubeadm/kubectl, firewall)
scp -r infrastructure/kubernetes/cluster/kubeadm root@<master-ip>:/root/
scp -r infrastructure/kubernetes/cluster/kubeadm root@<worker-ip>:/root/
ssh root@<master-ip> /root/kubeadm/01-prepare-node.sh eagleup-master-01 <master-ip> <worker-ip>
ssh root@<worker-ip> /root/kubeadm/01-prepare-node.sh eagleup-worker-01 <master-ip> <worker-ip>

# [master] kubeadm init, kubectl, Calico, labels, prints the worker's join command
ssh root@<master-ip> /root/kubeadm/02-init-master.sh

# [worker] paste the join command it printed (never save it anywhere: it lets a machine join the cluster)
ssh root@<worker-ip> 'kubeadm join k8s-api.eagleup.internal:6443 --token … --discovery-token-ca-cert-hash sha256:…'

# [master] label the worker
ssh root@<master-ip> /root/kubeadm/03-after-join.sh
```

Check:

```bash
ssh root@<master-ip> kubectl get nodes -L eagleup.io/node-role
# eagleup-master-01   Ready   control-plane   master
# eagleup-worker-01   Ready   <none>          worker
```

**[admin]** copy the cluster's admin config to your laptop as a separate context (and keep it private):

```bash
scp root@<master-ip>:/etc/kubernetes/admin.conf ~/.kube/eagleup-vps.conf
# the API name must resolve on your laptop too:
echo "<master-ip> k8s-api.eagleup.internal" | sudo tee -a /etc/hosts
export KUBECONFIG=~/.kube/eagleup-vps.conf
kubectl get nodes
```

To grow into the company's HA layout later: add the HAProxy from the guide, point `k8s-api.eagleup.internal` at it
on every node, and join two more masters with `kubeadm token create --print-join-command --certificate-key …`.
Nothing already running changes.

---

## 4. Point the repository at GitLab and the VPS names

```bash
# [admin] in the eagleup repository, on a branch, then merge to qa and main as usual
WORKER_IP=203-0-113-11                      # the worker's IP with dashes
REPO=https://gitlab.com/pauloskidus48/eagleup.git
K=infrastructure/kubernetes

# (the repository URL already points at GitLab: argocd/apps/settings.yaml, argocd/root.yaml, platform/values/jenkins.yaml)
sed -i "s#qa.eagleup.localhost#qa.$WORKER_IP.sslip.io#g; s#http://#https://#g" $K/envs/qa/kustomization.yaml
sed -i "s#eagleup.localhost#$WORKER_IP.sslip.io#g; s#http://#https://#g" $K/envs/prod/kustomization.yaml
sed -i "s#eagleup.localhost#$WORKER_IP.sslip.io#g" $K/platform/values/argocd.yaml $K/platform/values/jenkins.yaml \
  $K/platform/values/grafana.yaml infrastructure/jenkins/Jenkinsfile
git diff --stat
```

Review the diff (only URLs and hostnames should change), commit, push to `qa` and `main`.

---

## 5. Bootstrap the platform

```bash
# [admin] kubectl pointed at the VPS cluster (KUBECONFIG above); the GitLab project token eagleup-ci
# (read_repository + write_repository) lets Argo CD read the private repository for the very first sync
GITLAB_TOKEN=<token> infrastructure/kubernetes/cluster/bootstrap.sh vps
```

It installs local-path-provisioner, then the platform with `cluster/platform-apply.sh` (Argo CD, Traefik, Vault, the
Vault operator, MinIO), initialises and configures Vault, applies the rest of the platform (Jenkins, Prometheus,
Grafana) and the qa and prod environments, hands Argo CD the root Application (which deploys the services from
GitLab), and gives Jenkins its read-only Argo CD token.

As soon as Vault is up, store the same token (and the Docker Hub token) in it, so the cluster keeps them from then on
(section 6, step 1). From then on Argo CD and Jenkins read them from Vault; the bootstrap-only secret
(`argocd/eagleup-repo-bootstrap`) can be deleted.

**Vault keys.** `vault-bootstrap.py` saved the 5 unseal keys and the root token to
`infrastructure/vault/.secrets/cluster-<context>-init.json` on your laptop. On the VPS day:

1. Give 3 of the keys to 3 different people (password manager), keep the other 2 offline.
2. Revoke the root token once everything works: `vault token revoke <root token>` (a new one can be made with the
   keys when needed: `vault operator generate-root`).
3. Delete the file.

After every restart of the master (or of the `vault-0` pod) Vault is sealed: three key holders run
`kubectl -n platform exec -it vault-0 -- vault operator unseal` once each (or `vault-bootstrap.py --unseal` while
the file still exists). Pods that already have their secrets keep running; new pods wait until it is unsealed.

---

## 6. GitLab access, webhooks and branch protection

1. **The tokens in Vault** (Argo CD reads with it, Jenkins pushes the image-tag commits with it):

   ```bash
   python3 infrastructure/kubernetes/cluster/vault-set.py eagleup/ci/git GIT_USERNAME=eagleup-ci GIT_TOKEN=<GitLab token>
   python3 infrastructure/kubernetes/cluster/vault-set.py eagleup/ci/dockerhub DOCKERHUB_USERNAME=santos44 DOCKERHUB_TOKEN=<new Docker Hub token>
   python3 infrastructure/kubernetes/cluster/vault-set.py eagleup/qa/app eagleup/prod/app TELEGRAM_API_ID=<id> TELEGRAM_API_HASH=<hash>
   ```

   The Vault Secrets Operator delivers them (to Argo CD as `argocd/eagleup-repo`, to Jenkins as credentials) within 5
   minutes.

2. **Webhooks**, so builds and syncs start at once instead of waiting for the 2-minute scan:
   - GitLab → Settings → Webhooks → `https://jenkins.<worker-ip>.sslip.io/project/eagleup` (push events) for Jenkins
     (gitlab-plugin), or keep the scan.
   - GitLab → Settings → Webhooks → `https://argocd.<worker-ip>.sslip.io/api/webhook` (push events) for Argo CD.

3. **Protected branches** (GitLab → Settings → Repository → Protected branches):
   - `qa`: merge allowed for Developers, push allowed for no one except the Jenkins user (its tag commits).
   - `main`: merge allowed for Maintainers (the release approvers), push allowed for no one except the Jenkins user.
   - Merge request approvals: at least 1 for `qa`, the release approvers for `main`.
   - Neither branch can be deleted (protected branches can't).

4. **Release approvers in Jenkins**: set `RELEASE_APPROVERS` in the Jenkinsfile to their Jenkins user IDs.

---

## 7. TLS with Let's Encrypt

1. In `platform/values/traefik.yaml` uncomment `certificatesResolvers` and `persistence`, set the email, and add a
   redirect from HTTP to HTTPS:

   ```yaml
   ports:
     web:
       hostPort: 80
       redirections:
         entryPoint: { to: websecure, scheme: https, permanent: true }
   ```

2. In `envs/qa/kustomization.yaml` and `envs/prod/kustomization.yaml` add to the Ingress patch:

   ```yaml
   - op: add
     path: /metadata/annotations/traefik.ingress.kubernetes.io~1router.tls.certresolver
     value: letsencrypt
   - op: add
     path: /spec/tls
     value: [{ hosts: [<the hostname>] }]
   ```

   and the same annotation on the Argo CD, Jenkins and Grafana ingresses (their values files).

3. Commit to `main` (platform and prod) and `qa` (QA). Check: `curl -I https://qa.<worker-ip>.sslip.io`.

---

## 8. First runs

1. Jenkins: http(s)://jenkins.… → EagleUp → `qa` → **Build with Parameters** → `SERVICE_TARGET=all`. The first run
   builds every image and pushes it to Docker Hub; the QA overlays get the new tags; Argo CD deploys QA.
2. Open QA, create the first admin at `/super-admin/`, test.
3. Merge `qa` into `main` in GitLab. The prod run builds, waits for **Release to production** in Jenkins, deploys.

---

## 9. Verification commands

```bash
kubectl get nodes -L eagleup.io/node-role                          # both Ready, labelled
kubectl -n argocd get applications                                 # every app Synced / Healthy
kubectl -n qa get pods ; kubectl -n prod get pods                  # all Running / Ready
kubectl -n platform exec vault-0 -- vault status                   # Sealed: false
kubectl -n qa get secret eagleup-secrets dockerhub-pull            # synced from Vault
kubectl get pvc -A                                                 # all Bound, storage class local-retain
kubectl -n qa get cronjob nightly-backup                           # backups scheduled
curl -fsS https://qa.<worker-ip>.sslip.io/api/instances/ | head -c 200
# QA can't read prod's secrets (expect "permission denied"):
kubectl -n qa create token eagleup-vault --audience vault > /tmp/t && \
  kubectl -n platform exec -i vault-0 -- sh -c 'vault write -field=token auth/kubernetes/login role=eagleup-prod jwt=-' < /tmp/t
```

---

## 10. After the move

- Retire the laptop cluster: `kind delete cluster --name eagleup`.
- Rotate the Docker Hub token that was shared in chat.
- Copy the `backups` bucket off the VPS regularly (any S3-compatible storage or another machine), e.g. a cron on
  another machine: `mc mirror vps-minio/backups offsite/eagleup-backups`.
