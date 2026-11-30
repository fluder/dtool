from deploy.environment import EnvironmentFactory, LocalEnvironment
from deploy.jobs.remove_docker_service import remove_docker_service
from deploy.jobs.remove_kubernetes_service import remove_kubernetes_service


def stop_command(mode, stack, service_names):
    if isinstance(service_names, str):
        service_names = [service_names]
    services_to_stop = []
    for name in service_names:
        if name in stack.groups:
            print("\033[1;37;40mRemoving group %s @ %s\033[0m" % (name, mode))
            services_to_stop.extend(x.name for x in stack.groups[name])
        else:
            services_to_stop.append(name)
    for service_name in services_to_stop:
        print("\033[1;37;40mRemoving service %s @ %s\033[0m" % (service_name, mode))
        stop(mode, stack, service_name)


def stop(mode, stack, service_name):
    if mode == "dev":
        return stop_dev(stack, service_name)
    else:
        return stop_prod(stack, service_name)


def stop_dev(stack, service_name):
    local_env = LocalEnvironment()
    remove_docker_service(stack, local_env, service_name)


def stop_prod(stack, service_name):
    env = EnvironmentFactory.get_remote(stack.root_instance.public_ip, stack.root_instance.public_port)
    remove_kubernetes_service(stack, env, service_name)

