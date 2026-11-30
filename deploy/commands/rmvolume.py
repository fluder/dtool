from deploy.docker_manager import DockerManager
from deploy.environment import LocalEnvironment, EnvironmentFactory


def rmvolume_command(mode, stack, volume_name):
    if mode == "dev":
        rmvolume_dev(stack, volume_name)
    else:
        rmvolume_prod(stack, volume_name)


def rmvolume_dev(stack, volume_name):
    local_env = LocalEnvironment()
    docker_manager = DockerManager(stack, local_env)
    # containers = docker_manager.get_containers()
    # for name, values in containers.items():
    #     print(" - %s [%s]" % (name, values["State"]["Status"]))


def rmvolume_prod(stack, volume_name):
    for instance in stack.instances.values():
        env = EnvironmentFactory.get_remote(instance.public_ip, instance.public_port)
        env.run("rm -R /srv/volumes/%s" % volume_name)
