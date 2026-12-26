from deploy.commands.log import log_command
from deploy.docker_manager import DockerManager
from deploy.environment import EnvironmentFactory, LocalEnvironment
from deploy.jobs.deploy_docker_service import deploy_docker_service
from deploy.jobs.deploy_kubernetes_service import deploy_kubernetes_service
from deploy.kube_manager import KubeManager


def restart_command(mode, stack, service_names, follow=True):
    if isinstance(service_names, str):
        service_names = [service_names]
    print("\033[1;37;40mRestarting services %s @ %s\033[0m" % (", ".join(service_names), mode))
    services_to_restart = []
    for name in service_names:
        if name in stack.groups:
            print("\033[1;37;40mRestarting group %s @ %s\033[0m" % (name, mode))
            services_to_restart.extend(x.name for x in stack.groups[name])
        else:
            services_to_restart.append(name)
    for service_name in services_to_restart:
        print("\033[1;37;40mRestarting service %s @ %s\033[0m" % (service_name, mode))
        try:
            restart(mode, stack, service_name)
        except RuntimeError as error:
            print("\033[31mRestart failed for service %s: %s\033[0m" % (service_name, error))
            raise SystemExit(1)
    if follow and service_names:
        try:
            log_command(mode, stack, service_names[-1], follow=follow)
        except RuntimeError as error:
            print("\033[31mFollowing logs failed: %s\033[0m" % error)
            raise SystemExit(1)


def restart(mode, stack, service_name):
    if mode == "dev":
        return restart_dev(stack, service_name)
    else:
        return restart_prod(stack, service_name)


def restart_dev(stack, service_name):
    local_env = LocalEnvironment()
    docker_manager = DockerManager(stack, local_env)
    container_name = "%s-%s" % (stack.namespace, service_name)
    if container_name in docker_manager.get_containers():
        docker_manager.restart_container(container_name)
    else:
        deploy_docker_service("dev", stack, local_env, stack.services[service_name])


def restart_prod(stack, service_name):
    env = EnvironmentFactory.get_remote(stack.root_instance.public_ip, stack.root_instance.public_port)
    kube_manager = KubeManager(env)
    deployments = kube_manager.get_deployments(stack.namespace)
    if service_name in deployments:
        print(" - Restarting kubernetes deployment")
        kube_manager.restart_deployment(service_name, stack.namespace)
    else:
        print(
            " - Deployment %s not found in namespace %s; recreating it from the last pushed "
            "image/config, which may be a different build than the one that ran before" % (
                service_name,
                stack.namespace
            )
        )
        deploy_kubernetes_service("prod", stack, env, stack.services[service_name])
