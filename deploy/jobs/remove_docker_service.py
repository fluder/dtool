from deploy.docker_manager import DockerManager


def remove_docker_service(stack, env, service_name):
    docker_manager = DockerManager(stack, env)
    docker_manager.remove_container(stack.namespace + "-" + service_name)
