#!/usr/bin/env bash
# Bring EagleUp's platform up on a cluster, from nothing to "Argo CD deploys everything from Git". Safe to re-run.
#
#   GITLAB_TOKEN=<token> infrastructure/kubernetes/cluster/bootstrap.sh local   # the laptop: kind cluster
#   GITLAB_TOKEN=<token> infrastructure/kubernetes/cluster/bootstrap.sh vps   # the VPS cluster from cluster/kubeadm/ (kubectl
#                                                           # pointed at it); Git is GitLab
#
# Steps:
#   1. (local) create the kind cluster and load images this laptop already has into the nodes (saves downloads on a
#      slow connection); the local Git server only if settings.yaml points at it instead of GitLab
#   2. let the control plane ("master") run the platform tools, as on the 2-VPS cluster
#   3. (vps) install local-path-provisioner, the storage behind the "local-retain" volumes
#   4. install Argo CD with Helm, then hand it the root Application: from then on Argo CD installs and manages
#      everything else (Traefik, Vault, Jenkins, Grafana, Prometheus, QA, prod) from Git
#   5. initialise, unseal and configure Vault (cluster/vault-bootstrap.py)
#   6. give Jenkins its read-only Argo CD token and the MinIO backup users their access
set -euo pipefail
MODE=${1:-local}
cd "$(dirname "$0")/../../.."
REPO_ROOT=$PWD
K=infrastructure/kubernetes
ARGOCD_CHART_VERSION=$(sed -n '/chart: argo-cd/,/targetRevision/s/.*targetRevision: //p' $K/argocd/apps/platform.yaml)
REPO_URL=$(sed -n 's/^  repoURL: //p' $K/argocd/apps/settings.yaml)

say() { printf '\n==> %s\n' "$*"; }

# Copy an image from this laptop's Docker into every kind node. (Like "kind load docker-image", but for this
# platform only: Docker's containerd image store doesn't export the other platforms that command asks for.)
load_image() {
  for node in $(kind get nodes --name eagleup); do
    docker save --platform linux/amd64 "$1" \
      | docker exec -i "$node" ctr --namespace=k8s.io images import --digests --snapshotter=overlayfs - >/dev/null
  done
  echo "  loaded $1"
}

if [ "$MODE" = local ]; then
  say "kind cluster"
  kind get clusters | grep -qx eagleup || kind create cluster --config $K/cluster/kind-config.yaml
  kubectl config use-context kind-eagleup >/dev/null

  # Git: Argo CD and Jenkins read GitLab (argocd/apps/settings.yaml). Only when settings.yaml points at the local
  # stand-in (cluster/local-git-server.py, for working fully offline) is that server started and filled here.
  if echo "$REPO_URL" | grep -q '^http://172\.'; then
    say "local Git server (stand-in for GitLab)"
    if ! curl -fsS -m 3 "${REPO_URL}/info/refs?service=git-upload-pack" >/dev/null 2>&1; then
      nohup python3 $K/cluster/local-git-server.py > "${XDG_STATE_HOME:-$HOME/.local/state}/eagleup-git-server.log" 2>&1 &
      for _ in $(seq 30); do
        curl -fsS -m 3 "${REPO_URL}/info/refs?service=git-upload-pack" >/dev/null 2>&1 && break
        sleep 1
      done
    fi
    for branch in qa main; do
      git ls-remote --exit-code "$REPO_URL" "refs/heads/$branch" >/dev/null 2>&1 \
        || git -c http.postBuffer=1073741824 push "$REPO_URL" "HEAD:refs/heads/$branch"
    done
  fi

  say "load images this laptop already has into the nodes"
  for image in \
      hashicorp/vault:2.1.1 postgres:15.7-alpine valkey/valkey:7.2.11-alpine rabbitmq:3.13.6-management-alpine \
      minio/minio:RELEASE.2026-08-04T00-00-00Z docker:29.9.1-dind \
      docker.io/santos44/eagleup:jenkins-controller-2.580.1-1 docker.io/santos44/eagleup:jenkins-agent-2.580.1-1; do
    if docker image inspect "$image" >/dev/null 2>&1; then
      load_image "$image"
    fi
  done
  # app images built on this laptop (tags <service>-qa-<sha>), if any
  for image in $(docker images --format '{{.Repository}}:{{.Tag}}' | grep '^santos44/eagleup:\(api\|web\|admin\|space\|live\)-'); do
    load_image "docker.io/$image"
  done
fi

say "the master also runs the platform tools"
for node in $(kubectl get nodes -l node-role.kubernetes.io/control-plane -o jsonpath='{.items[*].metadata.name}'); do
  kubectl taint nodes "$node" node-role.kubernetes.io/control-plane:NoSchedule- 2>/dev/null || true
done
kubectl get nodes -L eagleup.io/node-role

if [ "$MODE" = vps ]; then
  say "storage: local-path-provisioner"
  kubectl apply -f https://raw.githubusercontent.com/rancher/local-path-provisioner/v0.0.32/deploy/local-path-storage.yaml
fi

say "Argo CD ${ARGOCD_CHART_VERSION}"
helm repo add argo https://argoproj.github.io/argo-helm >/dev/null 2>&1 || true
helm upgrade --install argocd argo/argo-cd --version "$ARGOCD_CHART_VERSION" --namespace argocd --create-namespace \
  -f $K/platform/values/argocd.yaml --wait --timeout 30m

say "Git credentials for Argo CD (the first sync)"
# Argo CD must read the private GitLab repository before it can install Vault, which later serves the token for good
# (argocd/eagleup-repo). So the first time, the token comes from the environment: GITLAB_TOKEN=<read token>.
if ! echo "$REPO_URL" | grep -q '^http://172\.' && ! kubectl -n argocd get secret eagleup-repo >/dev/null 2>&1; then
  : "${GITLAB_TOKEN:?set GITLAB_TOKEN to a GitLab token that can read the repository (first bootstrap only)}"
  kubectl -n argocd create secret generic eagleup-repo-bootstrap --from-literal=type=git --from-literal=url="$REPO_URL" \
    --from-literal=username=eagleup-ci --from-literal=password="$GITLAB_TOKEN" --dry-run=client -o yaml \
    | kubectl label --local -f - argocd.argoproj.io/secret-type=repository -o yaml | kubectl apply -f -
fi

say "root Application (Argo CD takes over from here)"
sed "s#repoURL: .*#repoURL: ${REPO_URL}#" $K/argocd/root.yaml | kubectl apply -f -
# GitLab is private: Argo CD reads it with the token in Vault (secret/eagleup/ci/git, synced into argocd/eagleup-repo
# by platform-secrets). The very first sync needs that token in Vault before Argo CD can read anything: on a new
# cluster, run vault-bootstrap.py and vault-set.py eagleup/ci/git ... as soon as Vault is up (see vps-migration.md).

say "waiting for Vault (Argo CD installs it)"
until kubectl -n platform get pod vault-0 >/dev/null 2>&1; do sleep 10; done
kubectl -n platform wait --for=jsonpath='{.status.phase}'=Running pod/vault-0 --timeout=60m
python3 $K/cluster/vault-bootstrap.py

say "Jenkins' read-only Argo CD token"
python3 $K/cluster/platform-access.py

say "done"
kubectl -n argocd get applications
echo
echo "Argo CD:  http://argocd.eagleup.localhost  (admin; password: kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d)"
echo "Jenkins:  http://jenkins.eagleup.localhost  (Vault secret/eagleup/ci/jenkins-admin)"
echo "Grafana:  http://grafana.eagleup.localhost  (Vault secret/eagleup/platform/grafana)"
echo "QA:       http://qa.eagleup.localhost       prod: http://eagleup.localhost"
