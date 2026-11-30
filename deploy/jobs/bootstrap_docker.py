from deploy.docker_manager import DockerManager


def bootstrap_docker(stack, env):
    docker_manager = DockerManager(stack, env)
    print(" - Creating docker networks / volumes")
    if stack.namespace != "default":
        docker_manager.add_network(stack.namespace)

    for instance in stack.instances.values():
        for volume in instance.volumes:
            if volume not in docker_manager.get_volumes():
                docker_manager.add_volume(volume)
