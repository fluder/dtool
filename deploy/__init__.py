"""Deployment tool.

Usage:
  d list
  d deploy [<services>...] [--no-follow]
  d stop <services>...
  d restart <services>... [--no-follow]
  d (log|logs) <services>... [--tail=<lines>] [--no-follow]
  d rmvolume <volume>
  d migrate [rollback] <service> [--rev=<rev>]{extend}
  d exec <service> <command>...
  d attach <service>
  d freeze
  d unfreeze
  d ssh <node>
  d kubectl [<args>] ...
  d bootstrap
  d gc

Every command above may be prefixed with an environment name, e.g.
`d test list`. The environment defaults to "prod" when omitted. Available
environments are the root keys of _stack/instances.yml (plus "dev", which
always runs locally).

Options:
  -h --help         Show this screen.
  --version         Show version.
  -0 --no-follow    Exit after deployment without following logs.
"""
import sys

import yaml
from docopt import docopt

from deploy.commands.attach import attach_command
from deploy.commands.bootstrap import bootstrap_command
from deploy.commands.kubectl import kubectl_command
from deploy.commands.restart import restart_command
from deploy.commands.rmvolume import rmvolume_command
from deploy.commands.ssh import ssh_command
from deploy.stack import Stack
from deploy.commands.list import list_command
from deploy.commands.deploy import deploy_command
from deploy.commands.log import log_command
from deploy.commands.stop import stop_command
from deploy.commands.freeze import freeze_command
from deploy.commands.unfreeze import unfreeze_command
from deploy.commands.migrate import migrate_command
from deploy.commands.exec import exec_command
from deploy.commands.gc import gc_command


def known_envs():
    try:
        with open("_stack/instances.yml") as fd:
            raw_envs = yaml.safe_load(fd) or {}
    except FileNotFoundError:
        # Outside a project dir: still allow `d --help` / usage output.
        raw_envs = {}
    return set(raw_envs.keys()) | {"dev"}


def main():
    argv = sys.argv[1:]
    envs = known_envs()
    env = "prod"
    if argv and argv[0] in envs:
        env = argv[0]
        argv = argv[1:]

    arguments = docopt(__doc__.format(extend=""), argv=argv, version="1.0")

    stack = Stack(
        env,
        vault_file="_stack/vault.yml",
        stack_vars_file="_stack/vars.yml",
        stack_file="_stack/stack.yml"
    )
    mode = stack.mode

    if arguments["deploy"]:
        deploy_command(mode, stack, arguments["<services>"] or None, follow=not arguments["--no-follow"])
    elif arguments["stop"]:
        stop_command(mode, stack, arguments["<services>"])
    elif arguments["restart"]:
        restart_command(mode, stack, arguments["<services>"], follow=not arguments["--no-follow"])
    elif arguments["log"] or arguments["logs"]:
        log_command(mode, stack, arguments["<services>"], arguments["--tail"], follow=not arguments["--no-follow"])
    elif arguments["list"]:
        list_command(mode, stack)
    elif arguments["rmvolume"]:
        rmvolume_command(mode, stack, arguments["<volume>"])
    elif arguments["exec"]:
        exec_command(mode, stack, arguments["<service>"], " ".join(arguments["<command>"]))
    elif arguments["attach"]:
        attach_command(mode, stack, arguments["<service>"])
    elif arguments["ssh"]:
        ssh_command(stack, arguments["<node>"])
    elif arguments["kubectl"]:
        kubectl_command(stack, arguments["<args>"])
    elif arguments["bootstrap"]:
        bootstrap_command(stack)
    elif arguments["migrate"]:
        migrate_command(mode, stack, arguments["<service>"], rollback=arguments["rollback"], rev=arguments["--rev"])
    elif arguments["freeze"]:
        freeze_command(mode, stack)
    elif arguments["unfreeze"]:
        unfreeze_command(mode, stack)
    elif arguments["gc"]:
        gc_command(stack)