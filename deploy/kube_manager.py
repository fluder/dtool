import json
import shlex
from io import StringIO

from time import monotonic, sleep

from copy import copy

from deploy.utils import render_template


DEFAULT_LOG_TIMEOUT = 120


class KubeManager:
    def __init__(self, env):
        self.env = env

    def get_containers(self, namespace=None):
        result = json.loads(self.env.run("kubectl get pods %s -o json" % (
            "--all-namespaces" if not namespace else "--namespace=" + namespace
        ), hide=True)["stdout"])

        res = {}
        for item in result["items"]:
            name = "%s" % item["metadata"]["name"]
            res[name] = copy(item["spec"]["containers"][0])
            res[name]["metadata"] = copy(item["metadata"])
            if "containerStatuses" in item["status"]:
                res[name]["status"] = copy(item["status"]["containerStatuses"][0])
            else:
                res[name]["status"] = None

        return res

    def get_deployments(self, namespace=None):
        result = json.loads(self.env.run("kubectl get deployments %s -o json" % (
            "--all-namespaces" if not namespace else "--namespace=" + namespace
        ), hide=True)["stdout"])
        res = {}
        for item in result["items"]:
            name = "%s" % item["metadata"]["name"]
            res[name] = copy(item["spec"]["template"])

        return res

    def add_deployment(
        self, image, name, namespace=None, instance=None, replicas=1, privileged=False, expose=None, expose_ip=None,
        volumes=None, envs=None, nonce=None, host_network=False, host_pid=False, mem_limit=None, is_oneshot=False, cmd=None,
        groups=None, local_image=None
    ):
        namespace = namespace or "default"
        self.env.run("cat /dev/null > /tmp/service.yml", hide=True)
        self.env.put(
            json.dumps(render_template(
                "deployment.yml",
                {
                    "name": name,
                    "image_name": image,
                    "instance_name": instance,
                    "namespace": namespace,
                    "replicas": int(replicas) if replicas else 1,
                    "nonce": nonce,
                    "host_network": host_network,
                    "host_pid": host_pid,
                    "is_oneshot": is_oneshot,
                    "privileged": privileged,
                    "cmd": shlex.split(cmd) if cmd else None,
                    "volumes": volumes,
                    "envs": {k: str(v) for k, v in envs.items()},
                    "mem_limit": mem_limit,
                    "groups": groups,
                    "local_image": local_image
                }
            )),
            "/tmp/deployment.json"
        )
        self.env.run("kubectl create -f /tmp/deployment.json", ignore_errors=True)
        self.env.run("cat /dev/null > /tmp/service.json", hide=True)
        self.env.put(
            json.dumps(render_template(
                "service.yml",
                {
                    "name": name,
                    "namespace": namespace
                }
            )),
            "/tmp/service.json"
        )
        self.env.run("kubectl create -f /tmp/service.json", ignore_errors=True)

        if expose and not host_network:
            for target_port, port in expose.items():
                target_port_str = str(target_port)
                if "/" in target_port_str:
                    port_num, proto = target_port_str.rsplit("/", 1)
                    protocol = proto.upper()
                else:
                    port_num = target_port_str
                    protocol = "TCP"
                service_suffix = target_port_str.replace("/", "-")
                self.env.run("cat /dev/null > /tmp/service.json", hide=True)
                self.env.put(
                    json.dumps(render_template(
                        "service-expose.yml",
                        {
                            "name": name,
                            "namespace": namespace,
                            "port": port,
                            "target_port": port_num,
                            "protocol": protocol,
                            "service_suffix": service_suffix,
                        }
                    )),
                    "/tmp/service.json"
                )
                self.env.run("kubectl create -f /tmp/service.json", ignore_errors=True)
                #
                # self.env.run(
                #     "kubectl delete service %s-%s --namespace=%s" % (
                #         name,
                #         target_port,
                #         namespace
                #     ),
                #     hide=True,
                #     ignore_errors=True
                # )
                # self.env.run(
                #     "kubectl expose deployment %s --port=%s --target-port=%s --namespace=%s --name=%s-%s --external-ip=%s" % (
                #         name,
                #         port,
                #         target_port,
                #         namespace,
                #         name,
                #         target_port,
                #         expose_ip
                #     ),
                #     hide=True,
                #     ignore_errors=True
                # )

    def wait_for_deployment(self, name, namespace=None, timeout=None):
        namespace = namespace or "default"
        if timeout is None:
            timeout = DEFAULT_LOG_TIMEOUT
        try:
            result = self.env.run(
                "sh -c 'kubectl rollout status deployment/%s --namespace=%s --timeout=%ss 2>&1; echo ROLLOUT_RC=$?'" % (
                    name,
                    namespace,
                    "%g" % timeout
                ),
                ignore_errors=True
            )
        except Exception as error:
            raise RuntimeError(
                "Deployment %s in namespace %s was not ready within %s seconds: %s" % (
                    name,
                    namespace,
                    timeout,
                    error
                )
            ) from error
        result = result or {}
        lines = [line for line in (result.get("stdout") or "").splitlines() if line.strip()]
        rc = lines.pop() if lines and lines[-1].startswith("ROLLOUT_RC=") else ""
        output = "\n".join(lines).strip() or (result.get("stderr") or "").strip()
        if rc != "ROLLOUT_RC=0":
            raise RuntimeError(
                "Deployment %s in namespace %s was not ready within %s seconds: %s" % (
                    name,
                    namespace,
                    timeout,
                    output or "kubectl rollout status failed"
                )
            )

    def restart_deployment(self, name, namespace=None, timeout=None):
        namespace = namespace or "default"
        try:
            self.env.run(
                "kubectl rollout restart deployment/%s --namespace=%s" % (
                    name,
                    namespace
                ),
                ignore_errors=False
            )
        except Exception as error:
            raise RuntimeError(
                "Failed to restart deployment %s in namespace %s: %s" % (
                    name,
                    namespace,
                    error
                )
            ) from error
        self.wait_for_deployment(name, namespace, timeout=timeout)

    def remove_deployment(self, name, namespace=None):
        namespace = namespace or "default"
        self.env.run(
            "kubectl delete service %s --namespace=%s" % (
                name,
                namespace
            ),
            ignore_errors=True
        )
        self.env.run(
            "kubectl delete deployment %s --namespace=%s" % (
                name,
                namespace
            ),
            ignore_errors=True
        )
        alive = True
        while alive:
            sleep(1)
            containers = self.get_containers(namespace)
            for container in containers:
                if container.startswith(name + "-"):
                    sleep(1)
                    break
            else:
                alive = False

    def logs(self, service, namespace=None, tail=100, follow=True, timeout=None):
        namespace = namespace or "default"
        if timeout is None:
            timeout = DEFAULT_LOG_TIMEOUT
        started_at = monotonic()
        while True:
            try:
                self.env.run(
                    "kubectl logs deployment/%s%s --tail=%s --namespace=%s --timestamps=true" % (
                        service,
                        " -f" if follow else "",
                        tail,
                        namespace
                    )
                )
                break
            except Exception as error:
                remaining = timeout - (monotonic() - started_at)
                if remaining <= 0:
                    raise RuntimeError(
                        "Timed out after %s seconds waiting for logs of service %s" % (
                            timeout,
                            service
                        )
                    ) from error
                sleep(min(1, remaining))

    def logs_group(self, group, namespace=None, tail=100, follow=True, timeout=None):
        namespace = namespace or "default"
        if timeout is None:
            timeout = DEFAULT_LOG_TIMEOUT
        started_at = monotonic()
        while True:
            try:
                self.env.run(
                    "kubectl logs --selector group_%s=true%s --tail=%s --namespace=%s --timestamps=true" % (
                        group,
                        " -f" if follow else "",
                        tail,
                        namespace
                    )
                )
                break
            except Exception as error:
                remaining = timeout - (monotonic() - started_at)
                if remaining <= 0:
                    raise RuntimeError(
                        "Timed out after %s seconds waiting for logs of group %s" % (
                            timeout,
                            group
                        )
                    ) from error
                sleep(min(1, remaining))

    def attach(self, service, namespace=None):
        self.env.run(
            "kubectl exec -ti deployment/%s --namespace=%s bash" % (
                service,
                namespace
            )
        )

    # def exec(self, service, command, namespace=None):
    #     namespace = namespace or "default"
    #     self.env.run(
    #         "kubectl exec deployment/%s -f --tail=%s --namespace=%s --timestamps=true" % (
    #             service,
    #             tail,
    #             namespace
    #         ))