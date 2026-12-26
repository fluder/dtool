# dtool — deployment tool

A minimal CLI for deploying Docker/Kubernetes stacks to remote hosts over SSH.
It reads a `_stack/` directory of YAML templates, renders them with Jinja2, and
drives `kubectl` on the target node.

## Install

```
pip install git+https://github.com/<owner>/dtool@<tag>
```

## Usage

The `d` script is the entry point. Commands are prefixed with an optional
environment name (default: `prod`):

```
d list                              # list services and their status
d deploy [<services>...]            # build and deploy (all if none given)
d restart <services>...             # restart on the same image (no rebuild)
d stop <services>...                # remove deployment and service
d log <services>...                 # tail logs
d exec <service> <command>...       # run a command in the container
d ssh <node>                        # SSH into a node
d bootstrap                         # first-time cluster setup
d gc                                # garbage-collect unused images

# use a named environment:
d test deploy webapp
```

## Deploy and restart behaviour

Prod deploys (`d deploy`, and the `registry` service deployed by `d bootstrap`)
wait for every Kubernetes deployment to become ready after creating it, one
service at a time, before moving to the next service and before following
logs. A wait failure prints `Deploy failed for service <name>: ...` and exits
nonzero without following logs; a failure on an earlier service stops later
deploys.

Deploy and restart share one wait, `KubeManager.wait_for_deployment`, which
runs the read-only `kubectl rollout status deployment/<name>
--namespace=<ns> --timeout=<N>s` for up to 120 seconds by default. A failed or
timed-out wait raises a clear error naming the deployment, namespace and
timeout together with `kubectl`'s own message.

`d restart <services>...` restarts Kubernetes deployments using their current
image (no build) and waits for them with the same mechanism:

- Services that declare `volumes` in `services.yml` get the `Recreate`
  deployment strategy in their rendered deployment template. The old pod
  stops before the new one starts, so two pods never mount the same volume at
  once; a short gap is expected. Stateless services keep Kubernetes' default
  `RollingUpdate` strategy. Existing deployments are not patched or migrated
  by restart: deployments created before this template change keep their
  strategy (default `RollingUpdate`) until they are redeployed with the new
  template.
- After `kubectl rollout restart`, restart waits for the deployment to become
  ready for up to 120 seconds. A failed or timed-out wait prints an error and
  exits nonzero.
- If the deployment does not exist, it is recreated from the last pushed
  image and service config (which may be a different build than the one that
  ran before); restart prints this clearly, then waits for the deployment to
  become ready.
- Following logs (`d restart`, `d log`, default follow mode) retries for at
  most 120 seconds while the pod is unavailable, then fails with an error
  instead of waiting forever. `--no-follow` skips log following but readiness
  is still awaited; `d log --no-follow` still exits after fetching logs.

## Stack layout

```
_stack/
  stack.yml          # top-level: namespace, !include instances + services
  instances.yml      # environments (prod/test) → host IPs
  services.yml       # service definitions (name → options)
  vars.yml           # Jinja2 variables rendered into stack.yml
  vault.yml          # secrets — gitignored, never committed (copy vault.example.yml)
  vault.example.yml  # all vault keys with placeholder values
  services/          # optional per-service yml fragments (!include from services.yml)
```

See `example/` for a minimal working layout.

## Variables (`vars.yml`)

`vars.yml` is rendered with `vault`, `mode` (`dev`/`prod`), `env` and
`project_dir` available, and its keys are then usable in `stack.yml` and
service definitions. Keys read by `d` itself:

- `stack_id` (required): unique id of the stack. `d` labels the docker
  networks, volumes, images and containers it creates with `STACK_ID=<stack_id>`
  and filters on that label, so pick a distinct value per project.
- `rsync_exclude` (optional): `;`-separated patterns not synced to the nodes
  for image builds.
- `docker_cache_limit` (optional, default `10GB`): build cache limit on nodes.

## Firewall

`d bootstrap` installs `/etc/dtool-firewall/apply.sh`, a small script with a
fixed nftables blocklist, applies it and enables `dtool-firewall.service` to
re-apply it at boot. Incoming traffic from outside on the node's outer network
interface(s) is dropped only for Kubernetes 6443, 10250 and 10256, etcd 2379
and 2380, UDP 8472 (pod network VXLAN) and TCP+UDP NodePorts 30000-32767,
for IPv4 and IPv6. Everything else, including SSH, 80/443 and project ports,
stays open; the list is fixed and not configurable.

The rules run in the `prerouting` hook at priority `mangle` (-150), before
kube-proxy's DNAT/redirect rules (`dstnat`, -100) and filter/ufw chains (0),
and only match the outer interface(s), so loopback and pod/bridge/tunnel
traffic keep working. On multi-node clusters the other node addresses may
still reach UDP 8472 and TCP 6443, 10250, 2379 and 2380. ufw is not changed.

## Secrets and SSH key

`vault.yml` holds secrets (passwords, tokens, domains). It is loaded as a
Jinja2 template and its values are available as `{{ vault.<key> }}` in
`vars.yml` and service definitions.

SSH access uses `root.pem` (RSA private key) in the project root. Both files
are gitignored and must be present locally before running any deploy command.

`d bootstrap` needs a kubeadm join token per environment in `kubeadm.<env>.token`
(make one with `kubeadm token generate`); normal deploys do not use it.

## License

AGPL-3.0-or-later — see [LICENSE](LICENSE).
