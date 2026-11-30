from deploy.environment import EnvironmentFactory


def kubectl_command(stack, args):
    env = EnvironmentFactory.get_remote(stack.root_instance.public_ip, stack.root_instance.public_port)
    env.run_interactively("kubectl %s" % " ".join(args))
