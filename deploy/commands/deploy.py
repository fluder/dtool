from deploy.environment import LocalEnvironment, EnvironmentFactory
from deploy.jobs.bootstrap_docker import bootstrap_docker
from deploy.jobs.build_docker_image_prod import build_docker_image_prod

from deploy.jobs.build_docker_image_dev import build_docker_image_dev
from deploy.jobs.deploy_docker_service import deploy_docker_service
from deploy.jobs.deploy_kubernetes_service import deploy_kubernetes_service
from deploy.commands.log import log_command
from deploy.parallel_tui import run_parallel_tui


def deploy_command(mode, stack, service_names=None, background=False, follow=True):
    if service_names is None:
        service_names = []
    elif isinstance(service_names, str):
        service_names = [service_names]

    services_to_deploy = []
    for name in service_names:
        if name in stack.groups:
            print("\033[1;37;40mDeploying group %s\033[0m" % (name,))
            services_to_deploy.extend(stack.groups[name])
        else:
            services_to_deploy.append(stack.services[name])

    if mode == "dev" and len(services_to_deploy) > 1:
        run_parallel_tui([
            (service.name, lambda s=service: deploy_dev(stack, s))
            for service in services_to_deploy
        ])
    else:
        for service in services_to_deploy:
            print("\033[1;37;40mDeploying service %s\033[0m" % (service.name,))
            try:
                deploy(mode, stack, service)
            except RuntimeError as error:
                if mode != "prod":
                    raise
                print("\033[31mDeploy failed for service %s: %s\033[0m" % (service.name, error))
                raise SystemExit(1)

        if not background:
            log_command(mode, stack, service_names[-1], follow=follow)


def deploy(mode, stack, service):
    if mode == "dev":
        deploy_dev(stack, service)
    else:
        deploy_prod(stack, service)


def deploy_service(mode, stack, service_name):
    service = stack.services[service_name]
    print("\033[1;37;40mDeploying service %s @ %s\033[0m" % (service, mode))
    if mode == "dev":
        deploy_dev(stack, service)
    elif mode == "prod":
        deploy_prod(stack, service)


def deploy_dev(stack, service):
    local_env = LocalEnvironment()
    bootstrap_docker(stack, local_env)
    build_docker_image_dev(stack, local_env, service)
    deploy_docker_service("dev", stack, local_env, service)


def deploy_prod(stack, service):
    for instance in stack.instances.values():
        env = EnvironmentFactory.get_remote(instance.public_ip, instance.public_port)
        if service.replicas:
            build_docker_image_prod(stack, env, service)

    if service.instance:
        env = EnvironmentFactory.get_remote(service.instance.public_ip, service.instance.public_port)
        build_docker_image_prod(stack, env, service)

    env = EnvironmentFactory.get_remote(stack.root_instance.public_ip, stack.root_instance.public_port)
    deploy_kubernetes_service("prod", stack, env, service)
