#!/usr/bin/env bash
# Run on BOTH VPS, as root. Steps 1-7 of the company guide (k8s-ha-cluster-setup), for a RHEL-family system (dnf).
#   ./01-prepare-node.sh <this node's hostname> <master IP> <worker IP>
#   e.g. ./01-prepare-node.sh eagleup-master-01 203.0.113.10 203.0.113.11
# Ubuntu/Debian: same steps with apt (see the comments marked "Ubuntu").
set -euo pipefail
HOSTNAME_NEW=$1 MASTER_IP=$2 WORKER_IP=$3
K8S_MINOR=v1.36   # the same minor version as the local kind cluster; the guide's v1.29 is out of support

# 1. hostname and 2. /etc/hosts
hostnamectl set-hostname "$HOSTNAME_NEW"
grep -q eagleup-master-01 /etc/hosts || cat >> /etc/hosts <<HOSTS
$MASTER_IP eagleup-master-01 k8s-api.eagleup.internal
$WORKER_IP eagleup-worker-01
HOSTS

# 3. swap off (Kubernetes requires it)
swapoff -a
sed -i '/\sswap\s/d' /etc/fstab

# 4. kernel modules and 5. sysctl
cat > /etc/modules-load.d/k8s.conf <<MODS
overlay
br_netfilter
MODS
modprobe overlay
modprobe br_netfilter
cat > /etc/sysctl.d/k8s.conf <<SYSCTL
net.bridge.bridge-nf-call-iptables  = 1
net.bridge.bridge-nf-call-ip6tables = 1
net.ipv4.ip_forward                 = 1
SYSCTL
sysctl --system >/dev/null

# 6. containerd, with the systemd cgroup driver
dnf config-manager --add-repo https://download.docker.com/linux/rhel/docker-ce.repo   # Ubuntu: Docker's apt repo
dnf install -y containerd.io                                                          # Ubuntu: apt-get install -y containerd.io
containerd config default > /etc/containerd/config.toml
sed -i 's/SystemdCgroup = false/SystemdCgroup = true/' /etc/containerd/config.toml
systemctl enable --now containerd
systemctl restart containerd

# 7. kubelet, kubeadm, kubectl (pinned minor version)
cat > /etc/yum.repos.d/kubernetes.repo <<REPO
[kubernetes]
name=Kubernetes
baseurl=https://pkgs.k8s.io/core:/stable:/${K8S_MINOR}/rpm/
enabled=1
gpgcheck=1
gpgkey=https://pkgs.k8s.io/core:/stable:/${K8S_MINOR}/rpm/repodata/repomd.xml.key
REPO
dnf install -y kubelet kubeadm kubectl                                               # Ubuntu: pkgs.k8s.io deb repo
systemctl enable --now kubelet

# SELinux permissive and the firewall (the guide's firewall-cmd): only what the cluster needs
setenforce 0 2>/dev/null || true
sed -i 's/^SELINUX=enforcing/SELINUX=permissive/' /etc/selinux/config 2>/dev/null || true
if command -v firewall-cmd >/dev/null; then
  firewall-cmd --permanent --add-port={6443,10250}/tcp          # API server (from the nodes and admins), kubelet
  firewall-cmd --permanent --add-port={179,4789}/tcp 2>/dev/null || true   # Calico BGP
  firewall-cmd --permanent --add-port=4789/udp                  # Calico VXLAN
  firewall-cmd --permanent --add-port={80,443}/tcp              # Traefik on the worker
  firewall-cmd --permanent --add-port=30000-32767/tcp           # NodePorts (not used, kept closed to the world by the provider firewall)
  firewall-cmd --reload
fi
echo "node prepared: $HOSTNAME_NEW"
