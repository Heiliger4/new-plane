#!/usr/bin/env bash
# Run on the MASTER only, as root, after 01-prepare-node.sh. Step 9-11 of the company guide, for one control plane.
# The API endpoint is a name (k8s-api.eagleup.internal, in /etc/hosts), not an IP: to grow into the company's
# HA layout later (HAProxy + 3 masters), point that name at the HAProxy and join more masters; nothing is rebuilt.
set -euo pipefail
CALICO_VERSION=v3.31.0

kubeadm init \
  --control-plane-endpoint "k8s-api.eagleup.internal:6443" \
  --upload-certs \
  --pod-network-cidr=192.168.0.0/16

mkdir -p "$HOME/.kube"
cp -f /etc/kubernetes/admin.conf "$HOME/.kube/config"
chown "$(id -u):$(id -g)" "$HOME/.kube/config"

# Calico (pinned; the guide's docs.projectcalico.org URL no longer serves the manifest)
kubectl create -f "https://raw.githubusercontent.com/projectcalico/calico/${CALICO_VERSION}/manifests/tigera-operator.yaml"
kubectl create -f "https://raw.githubusercontent.com/projectcalico/calico/${CALICO_VERSION}/manifests/custom-resources.yaml"

# labels used by the manifests: platform tools on the master, qa/prod on the worker
kubectl label node "$(hostname)" eagleup.io/node-role=master --overwrite
# the master also runs the platform tools (2 VPS only)
kubectl taint node "$(hostname)" node-role.kubernetes.io/control-plane:NoSchedule- || true

echo
echo "Now run on the worker the join command below (it expires in 24 hours; make a new one with"
echo "  kubeadm token create --print-join-command )."
echo "Don't save it in any document: it lets a machine join the cluster."
kubeadm token create --print-join-command
