import os


def attach_command(mode, stack, service):
    print("\033[1;37;40mAttaching to %s\033[0m" % (service, ))
    if mode == "dev":
        return attach_command_dev(stack, service)
    else:
        return attach_command_prod(stack, service)


def attach_command_dev(stack, service):
    os.system("docker exec -ti %s-%s bash" % (
        stack.namespace,
        service,
    ))


def attach_command_prod(stack, service):
    key_part = "-i root.pem"
    os.system("ssh -t root@%s %s \"kubectl exec -ti deployment/%s --namespace=%s -- bash\"" % (
        stack.root_instance.public_ip,
        key_part,
        service,
        stack.namespace
    ))
