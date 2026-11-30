from deploy.docker_manager import DockerManager
from deploy.utils import get_nonce


def deploy_docker_service(mode, stack, env, service):
    docker_manager = DockerManager(stack, env)
    print(" - Creating docker service")
    image_name = service.run or str(service)
    add_container_parms = {
        "image": image_name,
        "alias": str(service),
        "name": "%s-%s" % (stack.namespace, str(service)),
        "privileged": service.is_privileged,
        "volumes": service.volumes,
        "expose": service.expose,
        "envs": {**service.env, "_ENV": mode},
        "cmd": service.cmd
    }
    if stack.namespace != "default":
        add_container_parms["network"] = stack.namespace
    docker_manager.remove_container("%s-%s" % (stack.namespace, str(service)))
    docker_manager.add_container(**add_container_parms)
