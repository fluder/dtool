from deploy.environment import EnvironmentFactory


def gc_command(stack):
    master = stack.root_instance
    env = EnvironmentFactory.get_remote(master.public_ip, master.public_port)

    print("\033[1;37;40mGC: cleaning failed/succeeded pods on kube master\033[0m")
    ns = stack.namespace
    env.run("kubectl get pods --namespace=%s --field-selector=status.phase=Failed" % ns, ignore_errors=True)
    env.run("kubectl delete pods --namespace=%s --field-selector=status.phase=Failed" % ns, ignore_errors=True)
    env.run("kubectl delete pods --namespace=%s --field-selector=status.phase=Succeeded" % ns, ignore_errors=True)

    for name, instance in stack.instances.items():
        print("\033[1;37;40mGC: docker system prune on %s\033[0m" % name)
        node_env = EnvironmentFactory.get_remote(instance.public_ip, instance.public_port)
        node_env.run("docker system prune -f", ignore_errors=True)
