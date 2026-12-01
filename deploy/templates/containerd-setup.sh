#!/bin/bash
# Writes /etc/containerd/config.toml for kubeadm. Works with both containerd 1.x and 2.x configs:
#   1.x tables: [plugins."io.containerd.grpc.v1.cri"...]
#   2.x tables: [plugins.'io.containerd.cri.v1.runtime'...] / [plugins.'io.containerd.cri.v1.images'...]
set -euo pipefail

CONFIG=/etc/containerd/config.toml
CERTS_DIR=/etc/containerd/certs.d

mkdir -p /etc/containerd
containerd config default > "$CONFIG"

# kubelet uses the systemd cgroup driver: drop any existing SystemdCgroup line and set it on the runc options table.
sed -i -E '/^\s*SystemdCgroup\s*=/d; /runtimes\.runc\.options\]\s*$/a SystemdCgroup = true' "$CONFIG"

# Registry settings come from hosts.toml files under $CERTS_DIR; the CRI registry config_path defaults to empty, so point it there.
sed -i -E "/\.registry\]\s*$/,/^\s*\[/ s#^(\s*config_path\s*=\s*)(\"\"|'')#\1'$CERTS_DIR'#" "$CONFIG"

# Private registry on registry:5000 is plain HTTP.
mkdir -p "$CERTS_DIR/registry:5000"
cat > "$CERTS_DIR/registry:5000/hosts.toml" <<'HOSTS'
server = "http://registry:5000"

[host."http://registry:5000"]
  capabilities = ["pull", "resolve", "push"]
  skip_verify = true
HOSTS

if ! grep -qE '^\s*SystemdCgroup = true' "$CONFIG"; then
    echo "containerd-setup: could not set SystemdCgroup = true in $CONFIG" >&2
    exit 1
fi
if ! grep -qE "^\s*config_path\s*=.*$CERTS_DIR" "$CONFIG"; then
    echo "containerd-setup: registry config_path does not include $CERTS_DIR in $CONFIG" >&2
    exit 1
fi
