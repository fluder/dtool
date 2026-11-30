def bootstrap_kubernetes(stack, env):
    print(" - Creating kubernetes namespaces/labels")
    for instance in stack.instances.values():
        env.run("kubectl taint nodes %s node-role.kubernetes.io/master:NoSchedule-" % str(instance), hide=True, ignore_errors=True)
        env.run("kubectl label node %s node=\"%s\"" % (str(instance), str(instance)), hide=True, ignore_errors=True)
