from deploy.kube_manager import KubeManager


def remove_kubernetes_service(stack, env, service_name):
    kube_manager = KubeManager(env)
    kube_manager.remove_deployment(service_name, stack.namespace)
