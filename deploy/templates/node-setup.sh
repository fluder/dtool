#!/bin/bash
# Kernel and swap prerequisites for kubeadm/kubelet. Idempotent: safe to run on every bootstrap.
set -euo pipefail

# --- Kernel modules -------------------------------------------------------
# overlay: containerd snapshotter. br_netfilter: bridged pod traffic goes through netfilter.
# nf_tables (+ nf_conntrack): kube-proxy and flannel run in nftables mode (Ubuntu 26.04 has no legacy iptables setup).
cat > /etc/modules-load.d/kubernetes.conf <<'MODULES'
overlay
br_netfilter
nf_tables
nf_conntrack
MODULES
for module in overlay br_netfilter nf_tables nf_conntrack; do
    modprobe "$module"
done

# --- sysctl ---------------------------------------------------------------
cat > /etc/sysctl.d/99-kubernetes.conf <<'SYSCTL'
net.bridge.bridge-nf-call-iptables = 1
net.bridge.bridge-nf-call-ip6tables = 1
net.ipv4.ip_forward = 1
SYSCTL
sysctl --system > /dev/null

# --- Swap -----------------------------------------------------------------
# kubelet refuses to start while swap is on (failSwapOn), so turn it off now and keep it off after reboots.
swapoff -a
# Comment out swap entries in fstab.
sed -i -E '/^[^#].*\sswap\s/ s/^/#/' /etc/fstab
# Stop systemd from activating any swap unit (swap files, zram/zswap generators) at boot.
systemctl mask swap.target > /dev/null 2>&1
for unit in $(systemctl list-units --type=swap --all --no-legend --plain | awk '{print $1}'); do
    systemctl stop "$unit" || true
    systemctl mask "$unit" > /dev/null 2>&1 || true
done

# --- Checks ---------------------------------------------------------------
fail() { echo "node-setup: $*" >&2; exit 1; }
for module in overlay br_netfilter nf_tables; do
    grep -qw "^$module" /proc/modules || [ -d "/sys/module/$module" ] || fail "kernel module $module is not loaded"
done
[ "$(sysctl -n net.ipv4.ip_forward)" = "1" ] || fail "net.ipv4.ip_forward is not 1"
[ "$(sysctl -n net.bridge.bridge-nf-call-iptables)" = "1" ] || fail "net.bridge.bridge-nf-call-iptables is not 1"
[ -z "$(swapon --show --noheadings)" ] || fail "swap is still active: $(swapon --show --noheadings)"
