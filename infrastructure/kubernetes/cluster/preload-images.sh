#!/usr/bin/env bash
# For a slow internet connection: download every image the platform and the environments need with Docker on this
# machine (resumable, retried), then copy them into the kind nodes, so the nodes never pull them themselves (their
# pulls time out on a slow link and start over). The list comes from the Helm charts at the versions and values
# Argo CD uses, plus the third-party images in the service manifests. Safe to re-run: present images are skipped.
#
#   infrastructure/kubernetes/cluster/preload-images.sh            # pull + load everything
#   infrastructure/kubernetes/cluster/preload-images.sh --list     # only print the list
#
# Not needed on the VPS (its connection pulls images directly).
set -uo pipefail
cd "$(dirname "$0")/../../.."
K=infrastructure/kubernetes
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

images() {
  # every Helm app in argocd/apps/platform.yaml: repoURL, chart, version, values file
  python3 - "$K/argocd/apps/platform.yaml" <<'EOF' | while read -r repo chart version values; do
import sys, re
docs = open(sys.argv[1]).read().split("\n---\n")
for d in docs:
    m = re.search(r"- repoURL: (\S+)\n\s+chart: (\S+)\n\s+targetRevision: (\S+)", d)
    v = re.search(r'valueFiles: \["\$values/([^"]+)"\]', d)
    if m and v:
        print(m.group(1), m.group(2), m.group(3), v.group(1))
EOF
    helm template x "$chart" --repo "$repo" --version "$version" -f "$values" 2>/dev/null \
      | grep -E '^\s+image:' | grep -v -E 'bats|test' | sed -E 's/.*image: *"?([^" ]+)"?.*/\1/'
  done
  # third-party images in our own manifests (the app images come from the pipeline)
  grep -rhoE 'image: [a-z0-9./-]+:[A-Za-z0-9._-]+' $K/services $K/envs $K/platform/base | sed 's/image: //' \
    | grep -v '^eagleup-'
}

images | sed -E 's#^docker\.io/library/##; s#^docker\.io/##' | sort -u > "$WORK/list"
if [ "${1:-}" = --list ]; then cat "$WORK/list"; exit 0; fi

nodes=$(kind get nodes --name eagleup)
while read -r image; do
  # already in every node?
  missing=0
  for node in $nodes; do
    docker exec "$node" crictl inspecti "$image" >/dev/null 2>&1 || missing=1
  done
  [ "$missing" = 0 ] && { echo "present  $image"; continue; }
  for attempt in 1 2 3 4 5 6; do
    docker pull --platform linux/amd64 -q "$image" >/dev/null 2>&1 && break
    echo "  retry $attempt: $image"; sleep 10
  done
  for node in $nodes; do
    docker save --platform linux/amd64 "$image" \
      | docker exec -i "$node" ctr --namespace=k8s.io images import --digests --snapshotter=overlayfs - >/dev/null 2>&1
  done
  echo "loaded   $image"
done < "$WORK/list"
