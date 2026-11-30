import re

from deploy.docker_manager import DockerManager
from deploy.environment import LocalEnvironment, EnvironmentFactory
from deploy.kube_manager import KubeManager

# Fallback only: pods from deployment.yml carry the service name in the 'name' label.
# The ReplicaSet hash length varies (seen: 8 chars), so don't pin it.
_K8S_POD_SUFFIX = re.compile(r'-[a-z0-9]+-[a-z0-9]{5}$')


def list_command(mode, stack):
    if mode == "dev":
        list_dev(stack)
    else:
        list_prod(stack)


def list_dev(stack):
    local_env = LocalEnvironment()
    docker_manager = DockerManager(stack, local_env)
    containers = docker_manager.get_containers()
    for service_name in stack.services:
        container_name = stack.namespace + "-" + service_name
        if container_name in containers:
            status = containers[container_name]["State"]["Status"]
        else:
            status = "stopped"
        print("%s [%s]" % (service_name, status))


def list_prod(stack):
    env = EnvironmentFactory.get_remote(stack.root_instance.public_ip, stack.root_instance.public_port)
    kube_manager = KubeManager(env)
    containers = kube_manager.get_containers(stack.namespace)
    service_status = {}
    for pod_name, values in containers.items():
        labels = (values.get("metadata") or {}).get("labels") or {}
        service = labels.get("name") or _K8S_POD_SUFFIX.sub("", pod_name)
        if values["status"] and "state" in values["status"]:
            status = list(values["status"]["state"].keys())[0]
        else:
            status = "unknown"
        if service not in service_status:
            service_status[service] = status
    for service_name in stack.services:
        status = service_status.get(service_name, "stopped")
        print("%s [%s]" % (service_name, status))
