#!/bin/sh
# Fixed dtool firewall blocklist: applied during bootstrap and at boot by dtool-firewall.service.
# Re-running replaces the dtool_firewall table atomically, so it is safe to run again.
set -eu

NFT=${NFT:-nft}
command -v "$NFT" >/dev/null 2>&1 || { echo "dtool-firewall: nft command not found" >&2; exit 1; }

# Outer interface(s): interfaces that carry the server's default route(s).
ifaces=$(
    { ip -o -4 route show default 2>/dev/null || true; ip -o -6 route show default 2>/dev/null || true; } |
    awk '{for (i = 1; i <= NF; i++) if ($i == "dev") print $(i + 1)}' | sort -u
)
[ -n "$ifaces" ] || { echo "dtool-firewall: cannot determine the outer network interface" >&2; exit 1; }

jumps=
for name in $ifaces; do
    case "$name" in
        lo|*[!A-Za-z0-9_.:@+-]*)
            echo "dtool-firewall: invalid outer interface '$name'" >&2
            exit 1
            ;;
    esac
    jumps="${jumps}        iifname \"$name\" jump block
"
done

# The base chain accepts everything and only jumps to the block chain for
# packets arriving on the outer interface(s), so loopback, pod/bridge/tunnel
# interfaces and traffic to all other ports stay open. Priority mangle is -150:
# after conntrack (-200), before kube-proxy DNAT (dstnat, -100) and filter/ufw (0).
"$NFT" -f /dev/stdin <<EOF
add table inet dtool_firewall
delete table inet dtool_firewall
table inet dtool_firewall {
    chain prerouting {
        type filter hook prerouting priority mangle; policy accept;
${jumps}    }
    chain block {
{%- for peer in peers %}
{%- if ':' in peer %}
        ip6 saddr {{ peer }} udp dport 8472 accept
        ip6 saddr {{ peer }} tcp dport { 2379, 2380, 6443, 10250 } accept
{%- else %}
        ip saddr {{ peer }} udp dport 8472 accept
        ip saddr {{ peer }} tcp dport { 2379, 2380, 6443, 10250 } accept
{%- endif %}
{%- endfor %}
        # Block Kubernetes, etcd, VXLAN and NodePort ports from outside.
        tcp dport { 2379, 2380, 6443, 10250, 10256 } drop
        udp dport { 8472 } drop
        tcp dport 30000-32767 drop
        udp dport 30000-32767 drop
    }
}
EOF
