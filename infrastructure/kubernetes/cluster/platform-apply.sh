#!/usr/bin/env bash
# Apply the platform and the environments to the cluster kubectl points at. Argo CD deploys only the services; this
# is how everything around them gets there: our platform manifests (platform/base, platform/secrets), the Helm charts
# in platform/charts.conf with our values (platform/values/) and the two environments (envs/qa, envs/prod).
# Safe to re-run.
#
#   infrastructure/kubernetes/cluster/platform-apply.sh                     # everything, in order
#   infrastructure/kubernetes/cluster/platform-apply.sh traefik grafana     # only these
#   infrastructure/kubernetes/cluster/platform-apply.sh --diff [part...]    # show what would change, apply nothing
#
# Parts, in the order "everything" applies them: base argocd traefik vault vault-secrets-operator secrets jenkins
# prometheus grafana qa prod. A fresh cluster also needs Vault initialised between vault and secrets (bootstrap.sh
# does that).
#
# Apply envs/qa from the qa branch and envs/prod from main: the files on disk are what gets applied.
# Nothing is ever deleted: a resource removed from Git stays in the cluster until it is deleted by hand.
set -euo pipefail
cd "$(dirname "$0")/../../.."
K=infrastructure/kubernetes
CHARTS=$K/platform/charts.conf
ALL="base argocd traefik vault vault-secrets-operator secrets jenkins prometheus grafana qa prod"

DIFF=false
if [ "${1:-}" = --diff ]; then DIFF=true; shift; fi
PARTS=${*:-$ALL}

say() { printf '\n==> %s\n' "$*"; }

# $1 becomes the namespace of every namespaced resource that names none (as Argo CD's destination namespace did)
default_namespace() {
  python3 -c '
import sys, yaml, subprocess
ns = sys.argv[1]
docs = [d for d in yaml.safe_load_all(sys.stdin) if d]
cluster = set(subprocess.run(["kubectl", "api-resources", "--namespaced=false", "--no-headers"],
                             capture_output=True, text=True, check=True).stdout.split())
cluster |= {d["spec"]["names"]["kind"] for d in docs
            if d.get("kind") == "CustomResourceDefinition" and d["spec"].get("scope") == "Cluster"}
for d in docs:
    if d.get("kind") not in cluster:
        d.setdefault("metadata", {}).setdefault("namespace", ns)
yaml.safe_dump_all(docs, sys.stdout, sort_keys=False)
' "$1"
}

# server-side apply, taking over fields Argo CD used to own; or only the diff. $1: namespace for resources without one
apply() {
  if $DIFF; then
    default_namespace "$1" | kubectl diff --server-side --force-conflicts -f - || [ $? = 1 ]
  else
    default_namespace "$1" | kubectl apply --server-side --force-conflicts --field-manager=platform-apply -f -
  fi
}

chart() {
  local line release namespace repo name version
  line=$(grep -E "^$1\s" "$CHARTS") || { echo "no chart '$1' in $CHARTS" >&2; exit 1; }
  read -r release namespace repo name version <<<"$line"
  say "$release ($name $version)"
  if [ "$release" = argocd ]; then
    # Argo CD itself is a real Helm release (installed with helm by bootstrap.sh)
    if $DIFF; then
      helm template argocd "$name" --repo "$repo" --version "$version" -n argocd -f $K/platform/values/argocd.yaml \
        --include-crds --no-hooks --skip-tests | apply argocd
    else
      helm upgrade --install argocd "$name" --repo "$repo" --version "$version" --namespace argocd --create-namespace \
        -f $K/platform/values/argocd.yaml --wait --timeout 30m
    fi
    return
  fi
  # the other charts are rendered and applied (they never were Helm releases: Argo CD rendered them the same way).
  # No hooks: Argo CD skipped the test hooks, and a pre-delete hook must not run on install.
  helm template "$release" "$name" --repo "$repo" --version "$version" --namespace "$namespace" \
    -f "$K/platform/values/$release.yaml" --include-crds --no-hooks --skip-tests \
    | apply "$namespace"
  $DIFF || wait_for_crds
}

# a chart's or the platform's custom resource types must be usable before the next part creates such resources
wait_for_crds() { kubectl wait crd --all --for condition=Established --timeout=5m >/dev/null; }

for part in $PARTS; do
  case $part in
    base)    say "platform/base";    kubectl kustomize $K/platform/base | apply platform ;;
    secrets) say "platform/secrets"; kubectl kustomize $K/platform/secrets | apply platform ;;
    qa|prod) say "envs/$part";       kubectl kustomize $K/envs/$part | apply "$part" ;;
    *)       chart "$part" ;;
  esac
done
