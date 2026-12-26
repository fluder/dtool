from deploy.environment import EnvironmentFactory

from deploy.jobs.bootstrap_instance import bootstrap_instance, get_kubeadm_token

from deploy.commands.deploy import deploy_command
from deploy.jobs.bootstrap_kubernetes import bootstrap_kubernetes


def bootstrap_command(stack):
    get_kubeadm_token(stack)  # fail fast, before touching any node
    env = EnvironmentFactory.get_remote(stack.root_instance.public_ip, stack.root_instance.public_port)
    bootstrap_instance(stack, env, stack.root_instance)
    for instance in stack.instances.values():
        if instance.is_root:
            continue
        env = EnvironmentFactory.get_remote(instance.public_ip, instance.public_port)
        bootstrap_instance(stack, env, instance)
    bootstrap_kubernetes(stack, env)
    deploy_command(stack.mode, stack, "registry", follow=False)
