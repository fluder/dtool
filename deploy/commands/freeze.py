import json
from deploy.commands.stop import stop
from deploy.docker_manager import DockerManager
from deploy.environment import LocalEnvironment
from deploy.parallel_tui import run_parallel_tui


def freeze_command(mode, stack):
    if mode == "dev":
        freeze_dev(stack)
    else:
        freeze_prod(stack)


def freeze_dev(stack):
    local_env = LocalEnvironment()
    docker_manager = DockerManager(stack, local_env)
    containers = docker_manager.get_containers()
    active = []
    is_already_frozen = False
    try:
        with open(".frozen") as fd:
            pass
    except Exception:
        pass
    else:
        is_already_frozen = True
    for name, values in containers.items():
        if name.startswith(stack.namespace + "-"):
            active.append(name.split(stack.namespace + "-")[-1])
    if not is_already_frozen:
        with open(".frozen", "w") as fd:
            fd.write(json.dumps(active))
    run_parallel_tui([
        (service_name, lambda s=service_name: stop("dev", stack, s))
        for service_name in active
    ])

def freeze_prod(stack):
    raise NotImplementedError()
