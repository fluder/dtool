from deploy.commands.exec import exec_command


def migrate_command(mode, stack, service, rollback=False, rev=None):
    print("\033[1;37;40mMigrating service %s @ %s\033[0m" % (service, mode))
    if rollback:
        alembic_cmd = "alembic downgrade %s" % (rev or "-1")
    else:
        alembic_cmd = "alembic upgrade %s" % (rev or "head")
    exec_command(mode, stack, service, "bash -c 'cd infra && PYTHONPATH=.. %s'" % alembic_cmd)
