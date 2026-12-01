#!/bin/bash
# Writes /etc/containerd/config.toml for kubeadm and the plain-HTTP registry on registry:5000.
# Idempotent: runs on every bootstrap and restarts containerd only when something changed.
# Works with both containerd 1.x and 2.x configs:
#   1.x tables: [plugins."io.containerd.grpc.v1.cri"...]
#   2.x tables: [plugins.'io.containerd.cri.v1.runtime'...] / [plugins.'io.containerd.cri.v1.images'...]
set -euo pipefail

CONFIG=/etc/containerd/config.toml
CERTS_DIR=/etc/containerd/certs.d
HOSTS_FILE="$CERTS_DIR/registry:5000/hosts.toml"

fail() { echo "containerd-setup: $*" >&2; exit 1; }

NEW_CONFIG=$(mktemp)
NEW_HOSTS=$(mktemp)
trap 'rm -f "$NEW_CONFIG" "$NEW_HOSTS"' EXIT

containerd config default > "$NEW_CONFIG"

# kubelet uses the systemd cgroup driver: drop any existing SystemdCgroup line and set it on the runc options table.
sed -i -E '/^\s*SystemdCgroup\s*=/d; /runtimes\.runc\.options\]\s*$/a SystemdCgroup = true' "$NEW_CONFIG"

# Registry settings come from hosts.toml files under $CERTS_DIR; the CRI registry config_path defaults to empty, so point it there.
sed -i -E "/\.registry\]\s*$/,/^\s*\[/ s#^(\s*config_path\s*=\s*)(\"\"|'')#\1'$CERTS_DIR'#" "$NEW_CONFIG"

grep -qE '^\s*SystemdCgroup = true' "$NEW_CONFIG" || fail "could not set SystemdCgroup = true"
grep -qE "^\s*config_path\s*=.*$CERTS_DIR" "$NEW_CONFIG" || fail "registry config_path does not include $CERTS_DIR"

# Private registry on registry:5000 is plain HTTP.
cat > "$NEW_HOSTS" <<'HOSTS'
server = "http://registry:5000"

[host."http://registry:5000"]
  capabilities = ["pull", "resolve", "push"]
  skip_verify = true
HOSTS

changed=0
install_if_changed() {  # <new file> <target>
    if ! cmp -s "$1" "$2"; then
        mkdir -p "$(dirname "$2")"
        install -m 0644 "$1" "$2"
        echo "containerd-setup: updated $2"
        changed=1
    fi
}
install_if_changed "$NEW_CONFIG" "$CONFIG"
install_if_changed "$NEW_HOSTS" "$HOSTS_FILE"

systemctl enable containerd > /dev/null 2>&1
if [ "$changed" = 1 ] || ! systemctl is-active --quiet containerd; then
    # Running containers survive this: their shims are separate processes.
    systemctl restart containerd
fi
