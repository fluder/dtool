import os.path

from deploy.docker_manager import DockerManager


def build_docker_image_prod(stack, env, service):
    print("\033[1;37;40mBuilding docker image\033[0m")
    docker_manager = DockerManager(stack, env)

    print(" - Syncing project files")
    env.run("mkdir -p /home/ubuntu/serv_files_orig")
    env.sync(
        local_dir=".",
        exclude=[".git"] + stack.vars.get("rsync_exclude", "").split(";"),
        remote_dir="/home/ubuntu/serv_files_orig",
        delete=True
    )
    env.run("rm -R /home/ubuntu/serv_files", ignore_errors=True)
    env.run("cp -R /home/ubuntu/serv_files_orig /home/ubuntu/serv_files")
    env.cd("/home/ubuntu/serv_files")

    # print(" - Creating volume directories")
    # for volume in container.instance.volumes:
    #     env.run("mkdir -p /srv/volumes/" + volume.replace(".", "-").replace("_", "-"))

    print(" - Building docker image")
    if service.build:
        docker_manager.build_image("_lib", "%s_lib" % stack.namespace)
        docker_manager.build_image(service.build, str(service), docker_file=service.docker_file, build_args=service.build_args)
        result = docker_manager.push_image(str(service), "registry:5000")
        cleanup_docker_build_cache(stack, env)
        return result
    elif service.run:
        return docker_manager.pull_image(service.run)


def cleanup_docker_build_cache(stack, env):
    """Free the build host after a push: drop dangling images and cap the builder cache.

    The node runs workloads from containerd, so Docker's store only serves builds and
    kubelet's image GC can't free it. Never fails the deploy, but a failure is printed
    with its reason.
    """
    cap = stack.vars.get("docker_cache_limit") or "10GB"
    cmd = "docker image prune -f && docker builder prune -f --max-used-space %s" % cap
    print(" - Cleaning docker build cache (cap %s)" % cap)
    try:
        res = env.run("(%s) 2>&1; echo CLEANUP_RC=$?" % cmd, hide=True, ignore_errors=True)
        lines = [l for l in res["stdout"].splitlines() if l.strip()]
        rc = lines.pop() if lines and lines[-1].startswith("CLEANUP_RC=") else "CLEANUP_RC=?"
        if rc != "CLEANUP_RC=0":
            reason = lines[-1] if lines else (res["stderr"].strip() or "no output")
            print("\033[1;31m[cleanup] FAILED (deploy goes on, %s): %s\033[0m" % (rc, reason))
            return
        totals = [l.strip() for l in lines if l.lstrip().startswith("Total")]
        print("[cleanup] done: %s" % ("; ".join(totals) or "nothing to free"))
    except Exception as e:
        print("\033[1;31m[cleanup] FAILED (deploy goes on): %s: %s\033[0m" % (type(e).__name__, e))
