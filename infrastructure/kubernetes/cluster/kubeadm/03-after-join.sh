#!/usr/bin/env bash
# Run on the MASTER after the worker joined (kubectl get nodes shows both Ready).
set -euo pipefail
kubectl label node eagleup-worker-01 eagleup.io/node-role=worker --overwrite
kubectl get nodes -L eagleup.io/node-role
echo "Next: from the admin machine (kubectl pointed at this cluster): infrastructure/kubernetes/cluster/bootstrap.sh vps"
