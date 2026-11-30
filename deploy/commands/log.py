from deploy.environment import EnvironmentFactory, LocalEnvironment
from deploy.kube_manager import KubeManager
from deploy.docker_manager import DockerManager
from deploy.parallel_tui import run_parallel_tui


def log_command(mode, stack, service_names=None, tail=None, follow=True):
    tail = tail or 100
    if service_names is None:
        service_names = []
    elif isinstance(service_names, str):
        service_names = [service_names]

    services_to_log = []
    for name in service_names:
        if name in stack.groups:
            services_to_log.extend([s.name for s in stack.groups[name]])
        else:
            services_to_log.append(name)

    if len(services_to_log) > 1:
        if mode == "dev":
            run_parallel_tui([
                (name, lambda n=name: log_dev(stack, [n], tail, follow))
                for name in services_to_log
            ])
        else:
            run_parallel_tui([
                (name, lambda n=name: log_prod_service(stack, n, tail, follow))
                for name in services_to_log
            ])
    else:
        if mode == "dev":
            log_dev(stack, services_to_log, tail, follow)
        else:
            log_prod_service(stack, services_to_log[0], tail, follow)


def log_dev(stack, services, tail, follow=True):
    local_env = LocalEnvironment()
    docker_manager = DockerManager(stack, local_env)
    docker_manager.logs(["%s-%s " % (stack.namespace, x) for x in services], tail, follow)


def log_prod_service(stack, service, tail, follow=True):
    env = EnvironmentFactory.get_remote(stack.root_instance.public_ip, stack.root_instance.public_port)
    kube_manager = KubeManager(env)
    kube_manager.logs(service, namespace=stack.namespace, tail=tail, follow=follow)
