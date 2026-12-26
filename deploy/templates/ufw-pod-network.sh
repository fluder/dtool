#!/bin/bash
# Allows the flannel pod network through ufw on hosts where ufw is installed and active.
# Idempotent: ufw skips rules that already exist; this never enables ufw or changes other rules.
set -euo pipefail

fail() { echo "ufw-pod-network: $*" >&2; exit 1; }

if ! command -v ufw > /dev/null 2>&1; then
    echo "ufw-pod-network: ufw is not installed, skipping"
    exit 0
fi

status=$(LC_ALL=C ufw status) || fail "ufw status failed"
case "$status" in
    Status:\ active*) ;;
    Status:\ inactive*)
        echo "ufw-pod-network: ufw is inactive, skipping"
        exit 0
        ;;
    *) fail "unexpected ufw status output: $(printf '%s\n' "$status" | head -n 1)" ;;
esac

ufw allow from {{ pod_cidr }}
ufw route allow from {{ pod_cidr }}
ufw route allow to {{ pod_cidr }}
