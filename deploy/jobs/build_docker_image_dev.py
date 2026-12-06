import os
import tempfile

from deploy.docker_manager import DockerManager

DEPLOY_TMP_DIR = os.path.expanduser("~/.deploy")


def build_docker_image_dev(stack, env, service):
    os.makedirs(DEPLOY_TMP_DIR, exist_ok=True)
    docker_manager = DockerManager(stack, env)

    image_name = None
    if service.build:
        tmp_dir = tempfile.mktemp(dir=DEPLOY_TMP_DIR)
        env.run("cp -R %s %s" % ("_lib", tmp_dir), ignore_errors=False)
        docker_manager.build_image(tmp_dir, "%s_lib" % stack.namespace)
        env.run("rm -Rf %s" % tmp_dir, ignore_errors=True)
        image_name = str(service)
        tmp_dir = tempfile.mktemp(dir=DEPLOY_TMP_DIR)
        env.run("cp -R %s %s" % (service.build, tmp_dir), ignore_errors=False)
        docker_manager.build_image(tmp_dir, str(service), docker_file=service.docker_file, build_args=service.build_args)
        env.run("rm -Rf %s" % tmp_dir, ignore_errors=True)
    elif service.run:
        image_name = service.run
        docker_manager.pull_image(service.run)
    return docker_manager.get_images(get_all=True)[image_name.split(":")[0]]