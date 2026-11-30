import os

from deploy.environment import EnvironmentFactory


def exec_command(mode, stack, service, command):
    print("\033[1;37;40mExec in %s @ %s: %s\033[0m" % (service, mode, command))
    if mode == "dev":
        os.system("docker exec %s-%s %s" % (stack.namespace, service, command))
    else:
        env = EnvironmentFactory.get_remote(stack.root_instance.public_ip, stack.root_instance.public_port)
        env.run("kubectl exec deployment/%s --namespace=%s -- %s" % (service, stack.namespace, command))
