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
