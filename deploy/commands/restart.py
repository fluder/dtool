from deploy.commands.stop import stop_command
from deploy.commands.deploy import deploy_command


def restart_command(mode, stack, service_names, follow=True):
    if isinstance(service_names, str):
        service_names = [service_names]
    print("\033[1;37;40mRestarting services %s @ %s\033[0m" % (", ".join(service_names), mode))
    stop_command(mode, stack, service_names)
    deploy_command(mode, stack, service_names, follow=follow)

