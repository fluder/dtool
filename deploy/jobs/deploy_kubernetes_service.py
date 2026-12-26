from deploy.kube_manager import KubeManager
from deploy.utils import get_nonce


def deploy_kubernetes_service(mode, stack, env, service):
    print(" - Creating kubernetes deployment")
    kube_manager = KubeManager(env)

    # env.cd("/home/ubuntu/serv_files")
    volumes = service.volumes
    image_name = service.run or str(service)
    add_deployment_parms = {
        "instance": str(service.instance) if service.instance else None,
        "replicas": service.replicas,
        "image": image_name,
        "name": str(service),
        "namespace": stack.namespace,
        "cmd": service.cmd,
        "volumes": volumes,
        "expose": service.expose,
        "expose_ip": (
            service.instance.expose_ip or service.instance.public_ip if service.instance
            else stack.root_instance.expose_ip or stack.root_instance.public_ip
        ),
        "envs": {**service.env, "_ENV": mode},
        "privileged": service.is_privileged,
        "host_network": service.network == "host",
        "host_pid": service.pid == "host",
        "mem_limit": service.mem_limit,
        "groups": service.groups,
        "local_image": not service.run
    }
    if service.instance:
        add_deployment_parms["expose_ip"] = service.instance.expose_ip or service.instance.public_ip
    else:
        add_deployment_parms["expose_ip"] = stack.root_instance.expose_ip or stack.root_instance.public_ip
    nonce = get_nonce(add_deployment_parms)
    add_deployment_parms["nonce"] = nonce
    containers = kube_manager.get_deployments()
    if (str(service) in containers):
        kube_manager.remove_deployment(str(service), stack.namespace)

    containers = kube_manager.get_containers()
    if str(service) not in containers:
        kube_manager.add_deployment(**add_deployment_parms)
    kube_manager.wait_for_deployment(str(service), stack.namespace)
