import json
import re

from deploy.utils import wait_for_cloud_init

from deploy.utils import render_template_simple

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
        env.run("echo \"%s %s\" >> /etc/hosts" % (instance.public_ip, "registry"))
        env.run("echo %s > /etc/hostname" % str(instance))
        env.run("hostname %s" % str(instance))
        env.reboot()

    print(" - Checking for docker")
    if "command not found" in env.run("docker --version", hide=True, ignore_errors=True)["stderr"]:
        print(" - Setting up docker")
        env.put(
            render_template_simple("daemon.json", {}),
            "/tmp/daemon.json"
        )
        env.run("for pkg in docker.io docker-doc docker-compose docker-compose-v2 podman-docker containerd runc; do sudo apt-get -y remove $pkg; done")
        env.run("apt-get update -y && apt-get install -y ca-certificates curl")
        env.run("install -m 0755 -d /etc/apt/keyrings && curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc")
        env.run("chmod a+r /etc/apt/keyrings/docker.asc")
        env.run("echo \"deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo \"$VERSION_CODENAME\") stable\" | tee /etc/apt/sources.list.d/docker.list > /dev/null && apt-get update -y")
        env.run("apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin")
        env.run("systemctl enable docker")
        env.run("containerd config default > /tmp/config.toml")
        env.run("cp /tmp/daemon.json /etc/docker/daemon.json")
        env.run("cat /tmp/config.toml | sed \"s/SystemdCgroup = false/SystemdCgroup = true/\" > /tmp/config_1.toml")
        env.run('cat /tmp/config_1.toml | sed "s/registry.configs]/registry.configs]\\n[plugins.\\"io.containerd.grpc.v1.cri\\".registry.configs.\\"registry:5000\\"]\\n[plugins.\\"io.containerd.grpc.v1.cri\\".registry.configs.\\"registry:5000\\".tls]\\nca_file = \\"\\"\\ncert_file = \\"\\"\\ninsecure_skip_verify = true\\nkey_file = \\"\\"/" | sed "s/\\[plugins.\\"io.containerd.grpc.v1.cri\\".registry.mirrors]/\\[plugins.\\"io.containerd.grpc.v1.cri\\".registry.mirrors.\\"registry:5000\\"]\\nendpoint = [\\"http:\\/\\/registry:5000\\"]\\n[plugins.\\"io.containerd.grpc.v1.cri\\".registry.mirrors]/" > /etc/containerd/config.toml')
        env.run("systemctl enable containerd")
        env.run("systemctl restart containerd")
        env.run("systemctl restart docker")

    print(" - Checking for kubernetes")
    if "command not found" in env.run("kubeadm", hide=True, ignore_errors=True)["stderr"]:
        print(" - Setting up kubernetes")
        env.run("curl -s https://packages.cloud.google.com/apt/doc/apt-key.gpg | apt-key add")
        env.run("echo \"deb [signed-by=/etc/apt/keyrings/kubernetes-apt-keyring.gpg] https://pkgs.k8s.io/core:/stable:/v1.28/deb/ /\" | tee /etc/apt/sources.list.d/kubernetes.list")
        env.run("curl -fsSL https://pkgs.k8s.io/core:/stable:/v1.28/deb/Release.key | gpg --dearmor -o /etc/apt/keyrings/kubernetes-apt-keyring.gpg")
        env.run("apt-get update")
        env.run("apt-get install -y kubelet kubeadm kubectl kubernetes-cni")

    if instance.is_root:
        # Master
        if "No such file" in env.run("stat ~/.kube", hide=True, ignore_errors=True)["stderr"]:
            env.put(
                render_template_simple("kubeadm-args.yml", {"kubeadm_token": get_kubeadm_token(stack)}),
                "/tmp/kubeadm-args.yml"
            )
            env.run("kubeadm init --config /tmp/kubeadm-args.yml --ignore-preflight-errors=NumCPU,swap,SystemVerification")
            env.run("mkdir -p $HOME/.kube")
            env.run("cp -i /etc/kubernetes/admin.conf $HOME/.kube/config")
            env.run("kubectl apply -f https://raw.githubusercontent.com/coreos/flannel/master/Documentation/kube-flannel.yml")
            env.run("kubectl create namespace %s" % stack.namespace)
            env.run("kubectl taint nodes --all node-role.kubernetes.io/control-plane-")
    else:
        # Slave
        if "No such file" in env.run("stat ~/.kube_slave", hide=True, ignore_errors=True)["stderr"]:
            join_cmd = "kubeadm join %s:6443 --token %s --discovery-token-unsafe-skip-ca-verification --ignore-preflight-errors=NumCPU,SystemVerification,swap"
            # hide=True keeps the token out of the console; echo a masked copy instead.
            print("\033[32m    - [%s] Executing %s\033[0m" % (env.name, join_cmd % (stack.root_instance.public_ip, "******")))
            env.run(join_cmd % (stack.root_instance.public_ip, get_kubeadm_token(stack)), hide=True)
            env.run("touch ~/.kube_slave")
