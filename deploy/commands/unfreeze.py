import json
import os
from deploy.commands.deploy import deploy_dev
from deploy.docker_manager import DockerManager
from deploy.environment import LocalEnvironment
from deploy.parallel_tui import run_parallel_tui


def unfreeze_command(mode, stack):
    if mode == "dev":
        unfreeze_dev(stack)
    else:
        unfreeze_prod(stack)


def unfreeze_dev(stack):
    local_env = LocalEnvironment()
    docker_manager = DockerManager(stack, local_env)
    containers = docker_manager.get_containers()
    active = []
    for name, values in containers.items():
        if name.startswith(stack.namespace + "-"):
            active.append(name.split(stack.namespace + "-")[-1])
    with open(".frozen") as fd:
        frozen = json.loads(fd.read())
    to_deploy = set(frozen) - set(active)
    run_parallel_tui([
        (service_name, lambda s=service_name: deploy_dev(stack, stack.services[s]))
        for service_name in to_deploy
    ])
    os.unlink(".frozen")

def unfreeze_prod(stack):
    raise NotImplementedError()
