import os
from collections import defaultdict
from typing import Dict, Optional, List

from jinja2.exceptions import TemplateNotFound

from deploy.utils import render_template


class Instance:
    value: str
    expose_ip: Optional[str]
    public_ip: Optional[str]
    is_root: bool
    volumes: Optional[List]

    def __init__(self, value, expose_ip=None, public_ip=None, is_root=False, volumes=None):
        self.value = value
        self.domain = None
        self.public_ip = public_ip.split(":")[0]
        self.expose_ip = expose_ip
        try:
            self.public_port = int(public_ip.split(":")[1])
        except IndexError:
            self.public_port = 22
        self.is_root = is_root
        self.volumes = volumes or []
        self.containers = {}

    def set_containers(self, containers):
        self.containers = containers
        for container in self.containers.values():
            container.instance = self

    def __str__(self):
        return self.value


class Service:
    name: str
    instance: Optional[Instance]
    build: Optional[str]
    repo: Optional[str]
    repo_branch: Optional[str]
    docker_file: Optional[str]
    run: Optional[str]
    cmd: Optional[str]
    volumes: Optional[List]
    env: Optional[Dict]
    expose: Optional[Dict]
    is_privileged: bool
    network: str
    pid: Optional[str]
    mem_limit: Optional[str]
    replicas: Optional[int]
    groups: Optional[List[str]]
    build_args: Optional[Dict]

    def __init__(self, name, build=None, docker_file=None, run=None, cmd=None,
                 volumes=None, env=None, expose=None, is_privileged=False, network=None, pid=None, mem_limit=None,
                 instance=None, replicas=None, groups=None, build_args=None):
        self.name = name
        self.instance = None
        self.build = build
        self.docker_file = docker_file or "Dockerfile"
        self.run = run
        self.cmd = cmd
        self.volumes = volumes or {}
        self.env = env or {}
        self.expose = expose or {}
        self.is_privileged = is_privileged
        self.network = network or "overlay"
        self.pid = pid or None
        self.mem_limit = mem_limit or None
        self.instance = instance
        self.replicas = replicas
        self.groups = groups
        self.build_args = build_args or {}

    def __str__(self):
        return self.name


class Stack:
    env: str
    mode: str
    stack_file: str
    vault_file: str
    namespace: str
    known_envs: set
    instances: Dict[str, Instance]
    services: Dict[str, Service]
    groups: Dict[str, List[Service]]

    def __init__(self, env, stack_file, vault_file, stack_vars_file):
        self.env = env
        self.mode = "dev" if env == "dev" else "prod"
        self.stack_file = stack_file
        self.vault_file = vault_file
        self.stack_vars_file = stack_vars_file
        raw_data = self._process_templates()
        raw_envs = raw_data["instances"]
        self.known_envs = set(raw_envs.keys())
        raw_instances = raw_envs.get(env, {})
        raw_services = raw_data["services"]
        self.instances = {}
        self.services = {}
        self.groups = defaultdict(list)
        self.namespace = raw_data.get("namespace", "default")
        for instance, instance_opts in raw_instances.items():
            self.instances[instance] = Instance(
                value=instance,
                public_ip=instance_opts.get("public_ip"),
                expose_ip=instance_opts.get("expose_ip"),
                is_root=instance_opts.get("root") is True,
                volumes=instance_opts.get("volumes")
            )
        for service_name, service_opts in raw_services.items():
            service = self.services[service_name] = Service(
                name=service_name,
                build=service_opts.get("build"),
                docker_file=service_opts.get("docker_file"),
                run=service_opts.get("run"),
                cmd=service_opts.get("cmd"),
                volumes=service_opts.get("volumes", {}),
                env=service_opts.get("env"),
                expose=service_opts.get("expose"),
                is_privileged=service_opts.get("is_privileged") is True,
                network=service_opts.get("network"),
                pid=service_opts.get("pid"),
                mem_limit=service_opts.get("mem_limit"),
                instance=self.instances.get(service_opts["instance"]) if "instance" in service_opts else None,
                replicas=service_opts.get("replicas"),
                groups=service_opts.get("groups"),
                build_args=service_opts.get("build_args")
            )
            for group in (self.services[service_name].groups or []):
                self.groups[group].append(service)

    def _process_templates(self):
        project_dir = os.getcwd()
        self.vault = render_template(self.vault_file, {})
        self.vars = render_template(self.stack_vars_file, {
            "vault": self.vault,
            "mode": self.mode,
            "env": self.env,
            "project_dir": project_dir
        })
        self.vars["vault"] = self.vault
        self.vars["mode"] = self.mode
        self.vars["env"] = self.env
        self.vars["project_dir"] = project_dir
        return render_template(self.stack_file, self.vars)

    @property
    def root_instance(self):
        for instance in self.instances.values():
            if instance.is_root:
                return instance
