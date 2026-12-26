import json
import re

from deploy.utils import wait_for_cloud_init

from deploy.utils import render_template_simple

# Minor version of the pkgs.k8s.io apt repo; keep in sync with kubernetesVersion in templates/kubeadm-args.yml.
KUBERNETES_VERSION = "1.37"
# Docker apt repo codename used when download.docker.com has no repo for the host's Ubuntu release yet.
DOCKER_FALLBACK_CODENAME = "noble"
# Flannel pod subnet, shared by kubeadm-args.yml (podSubnet) and the ufw rules in ufw-pod-network.sh.
POD_CIDR = "10.244.0.0/16"

# Removes "registry" from every /etc/hosts line (a line whose only name it is goes, other names
# on a line stay) and appends the loopback line; a no-op when that is already the only mapping.
_REGISTRY_LINE_RE = r"^[^#]*[[:space:]]registry([[:space:]]|$)"
_REGISTRY_ONLY_RE = r"^[[:space:]]*[^#[:space:]]+[[:space:]]+registry[[:space:]]*(#.*)?$"
REGISTRY_HOSTS_CMD = (
    "if [ \"$(grep -cE '%(re)s' /etc/hosts)\" != 1 ] || ! grep -qE '^127\\.0\\.0\\.1[[:space:]]+registry[[:space:]]*$' /etc/hosts; "
    "then sed -i -E -e '/%(only)s/d' -e '/^[[:space:]]*#/!s/[[:space:]]+registry([[:space:]]|$)/\\1/g' /etc/hosts"
    " && echo '127.0.0.1 registry' >> /etc/hosts; fi"
) % {"re": _REGISTRY_LINE_RE, "only": _REGISTRY_ONLY_RE}

KUBEADM_TOKEN_RE = re.compile(r"^[a-z0-9]{6}\.[a-z0-9]{16}$")
# Placeholders from vault.example.yml / docs and the kubeadm docs example: publicly known, never valid.
KUBEADM_TOKEN_EXAMPLES = {"changeme", "abcdef.0123456789abcdef"}


def get_kubeadm_token(stack):
    """kubeadm bootstrap token for this env, from vault key kubeadm.<env>.token.

    Only needed for `d bootstrap` (kubeadm init/join); normal deploys never read it.
    """
    kubeadm = (stack.vault or {}).get("kubeadm")
    env_cfg = kubeadm.get(stack.env) if isinstance(kubeadm, dict) else None
    token = env_cfg.get("token") if isinstance(env_cfg, dict) else None
    if not token:
        raise SystemExit(
            "Missing vault key kubeadm.%s.token (needed for kubeadm init/join; expected "
            "kubeadm: {%s: {token: <value>}}). Generate one with `kubeadm token generate` "
            "and add it to vault.yml." % (stack.env, stack.env)
        )
    token = str(token).strip()
    if token in KUBEADM_TOKEN_EXAMPLES:
        raise SystemExit(
            "Vault key kubeadm.%s.token is still the example placeholder '%s'. "
            "Generate a real one with `kubeadm token generate`." % (stack.env, token)
        )
    if not KUBEADM_TOKEN_RE.match(token):
        raise SystemExit(
            "Invalid vault key kubeadm.%s.token: expected format [a-z0-9]{6}.[a-z0-9]{16} "
            "(generate one with `kubeadm token generate`)" % stack.env
        )
    return token


def bootstrap_instance(stack, env, instance):
    print("\033[1;37;40mBootstraping %s (%s)\033[0m" % (str(instance), instance.public_ip))
    wait_for_cloud_init(env)
    env.run("apt-get install -y software-properties-common", hide=True)
    print(" - Checking for curl")
    if "command not found" in env.run("curl", hide=True, ignore_errors=True)["stderr"]:
        env.run("apt-get install -y curl")

    print(" - Checking for hostname")
    if env.run("hostname", hide=True)["stdout"].strip() != str(instance):
        print(" - Setting up host")
        env.run("echo \"\" >> /etc/hosts")
        env.run("echo \"%s %s\" >> /etc/hosts" % (instance.public_ip, instance))
        env.run("echo %s > /etc/hostname" % str(instance))
        env.run("hostname %s" % str(instance))
        try:
            env.reboot()
        except RuntimeError as error:
            print(error)
            raise SystemExit(1)

    # The registry listens on loopback only (it must not be reachable from the internet),
    # so "registry" has to resolve to 127.0.0.1 on every node. Applied on every bootstrap:
    # it also replaces the public-IP line written by older versions.
    print(" - Pointing registry to 127.0.0.1")
    env.run(REGISTRY_HOSTS_CMD)

    print(" - Checking for docker")
    if "command not found" in env.run("docker --version", hide=True, ignore_errors=True)["stderr"]:
        print(" - Setting up docker")
        env.run("for pkg in docker.io docker-doc docker-compose docker-compose-v2 podman-docker containerd runc; do sudo apt-get -y remove $pkg; done")
        env.run("apt-get update -y && apt-get install -y ca-certificates curl")
        env.run("install -m 0755 -d /etc/apt/keyrings && curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc")
        env.run("chmod a+r /etc/apt/keyrings/docker.asc")
        codename = env.run(". /etc/os-release && echo $VERSION_CODENAME", hide=True)["stdout"].strip()
        if "ok" not in env.run("curl -fsI https://download.docker.com/linux/ubuntu/dists/%s/Release > /dev/null && echo ok" % codename, hide=True, ignore_errors=True)["stdout"]:
            # New Ubuntu releases get a Docker repo some time after launch; the latest LTS packages install fine meanwhile.
            print("\033[33m - Docker has no apt repo for '%s' yet, using '%s'\033[0m" % (codename, DOCKER_FALLBACK_CODENAME))
            codename = DOCKER_FALLBACK_CODENAME
        env.run("echo \"deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu %s stable\" | tee /etc/apt/sources.list.d/docker.list > /dev/null && apt-get update -y" % codename)
        env.run("apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin")
        env.run("systemctl enable docker")

    # Applied on every bootstrap, not only on a fresh docker install, so nodes set up earlier
    # (e.g. with the old containerd 1.x config) also get the registry:5000 settings.
    print(" - Configuring containerd")
    env.put(render_template_simple("containerd-setup.sh", {}), "/tmp/containerd-setup.sh")
    env.run("bash /tmp/containerd-setup.sh")
    print(" - Configuring docker")
    env.put(render_template_simple("daemon.json", {}), "/tmp/daemon.json")
    # Restart docker only when daemon.json changed: a restart stops containers run by docker.
    env.run("cmp -s /tmp/daemon.json /etc/docker/daemon.json || (install -m 0644 /tmp/daemon.json /etc/docker/daemon.json && systemctl restart docker)")

    print(" - Setting up kernel modules, sysctl and swap")
    env.put(render_template_simple("node-setup.sh", {}), "/tmp/node-setup.sh")
    env.run("bash /tmp/node-setup.sh")

    print(" - Allowing pod network through ufw")
    env.put(render_template_simple("ufw-pod-network.sh", {"pod_cidr": POD_CIDR}), "/tmp/ufw-pod-network.sh")
    env.run("bash /tmp/ufw-pod-network.sh")

    print(" - Blocking Kubernetes, etcd and VXLAN ports from outside")
    if "command not found" in env.run("nft --version", hide=True, ignore_errors=True)["stderr"]:
        env.run("apt-get install -y nftables")
    # Other cluster nodes keep their cluster ports; a single node has no peers.
    peers = sorted({str(other.public_ip) for other in stack.instances.values() if other is not instance})
    print(" - Installing dtool firewall script (cluster peers: %s)" % (", ".join(peers) or "none"))
    env.run("mkdir -p /etc/dtool-firewall && chmod 700 /etc/dtool-firewall", hide=True)
    env.put(render_template_simple("firewall.sh", {"peers": peers}), "/etc/dtool-firewall/apply.sh")
    env.run("chmod 700 /etc/dtool-firewall/apply.sh", hide=True)
    env.put(render_template_simple("dtool-firewall.service", {}), "/etc/systemd/system/dtool-firewall.service")
    env.run("systemctl daemon-reload && systemctl enable dtool-firewall.service && systemctl restart dtool-firewall.service", hide=True)

    print(" - Checking for kubernetes")
    if "command not found" in env.run("kubeadm", hide=True, ignore_errors=True)["stderr"]:
        print(" - Setting up kubernetes")
        # apt-key is gone on Ubuntu 26.04: keep the repo key in its own keyring and reference it via signed-by.
        env.run("install -m 0755 -d /etc/apt/keyrings")
        env.run("curl -fsSL https://pkgs.k8s.io/core:/stable:/v%s/deb/Release.key | gpg --dearmor --yes -o /etc/apt/keyrings/kubernetes-apt-keyring.gpg" % KUBERNETES_VERSION)
        env.run("chmod a+r /etc/apt/keyrings/kubernetes-apt-keyring.gpg")
        env.run("echo \"deb [signed-by=/etc/apt/keyrings/kubernetes-apt-keyring.gpg] https://pkgs.k8s.io/core:/stable:/v%s/deb/ /\" | tee /etc/apt/sources.list.d/kubernetes.list" % KUBERNETES_VERSION)
        env.run("apt-get update")
        env.run("apt-get install -y kubelet kubeadm kubectl kubernetes-cni")
        env.run("apt-mark hold kubelet kubeadm kubectl")

    if instance.is_root:
        # Master
        if "No such file" in env.run("stat ~/.kube", hide=True, ignore_errors=True)["stderr"]:
            env.put(
                render_template_simple("kubeadm-args.yml", {"kubeadm_token": get_kubeadm_token(stack), "pod_cidr": POD_CIDR}),
                "/tmp/kubeadm-args.yml"
            )
            env.run("kubeadm init --config /tmp/kubeadm-args.yml --ignore-preflight-errors=NumCPU,SystemVerification")
            env.run("mkdir -p $HOME/.kube")
            env.run("cp -i /etc/kubernetes/admin.conf $HOME/.kube/config")
            # Run flannel in nftables mode, like kube-proxy (see KubeProxyConfiguration in kubeadm-args.yml).
            env.run("curl -fsSL https://github.com/flannel-io/flannel/releases/latest/download/kube-flannel.yml -o /tmp/kube-flannel.yml")
            env.run("sed -i -E 's/\"EnableNFTables\": *false/\"EnableNFTables\": true/' /tmp/kube-flannel.yml")
            env.run("grep -q '\"EnableNFTables\": true' /tmp/kube-flannel.yml")
            env.run("kubectl apply -f /tmp/kube-flannel.yml")
            env.run("kubectl create namespace %s" % stack.namespace)
            env.run("kubectl taint nodes --all node-role.kubernetes.io/control-plane-")
    else:
        # Slave
        if "No such file" in env.run("stat ~/.kube_slave", hide=True, ignore_errors=True)["stderr"]:
            join_cmd = "kubeadm join %s:6443 --token %s --discovery-token-unsafe-skip-ca-verification --ignore-preflight-errors=NumCPU,SystemVerification"
            # hide=True keeps the token out of the console; echo a masked copy instead.
            print("\033[32m    - [%s] Executing %s\033[0m" % (env.name, join_cmd % (stack.root_instance.public_ip, "******")))
            env.run(join_cmd % (stack.root_instance.public_ip, get_kubeadm_token(stack)), hide=True)
            env.run("touch ~/.kube_slave")
