from deploy.environment import EnvironmentFactory


def ssh_command(stack, node):
    env = EnvironmentFactory.get_remote(stack.instances[node].public_ip, stack.root_instance.public_port)
    env.run_interactively("bash")
