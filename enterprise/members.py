"""Local operator management of access to individual projects."""

import argparse

from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert

from designer.records import log, members, projects, settings
from enterprise.storage import connect
from planner import control

FLAG = "project_membership"


def activate(engine, enable=False):
    with engine.begin() as db:
        if enable:
            created = db.execute(insert(settings).values(flag=FLAG).on_conflict_do_nothing())
            if created.rowcount:
                db.execute(delete(control.sessions))
                control.audit(db, "operator", "ENABLE_MEMBERSHIP")
        return db.scalar(select(settings.c.flag).where(settings.c.flag == FLAG)) is not None


def authorize(engine, pid, name):
    with engine.connect() as db:
        if not db.scalar(
            select(members.c.account).where(members.c.project_id == pid, members.c.account == name)
        ):
            raise control.Rule(404, "Project revision unavailable.")


def manage(engine, action, pid, name):
    with engine.begin() as db:
        db.exec_driver_sql("BEGIN IMMEDIATE")
        if not db.scalar(select(settings.c.flag).where(settings.c.flag == FLAG)):
            raise ValueError("Enable NA_PROJECT_ACL=1 and start the designer first.")
        latest = db.scalar(select(projects.c.latest).where(projects.c.id == pid))
        if not latest or not db.scalar(
            select(control.accounts.c.name).where(control.accounts.c.name == name)
        ):
            raise ValueError("Unknown project or account.")
        if action == "grant":
            result = db.execute(
                insert(members).values(project_id=pid, account=name).on_conflict_do_nothing()
            )
        elif action == "revoke":
            result = db.execute(
                delete(members).where(members.c.project_id == pid, members.c.account == name)
            )
            if not db.scalar(
                select(members.c.account)
                .join(control.accounts, control.accounts.c.name == members.c.account)
                .where(members.c.project_id == pid, control.accounts.c.role == "engineer")
            ):
                raise ValueError("Keep at least one engineer on this project.")
        else:
            raise ValueError("Unknown operation.")
        if not result.rowcount:
            raise ValueError("No membership change.")
        log(db, pid, latest, "operator", "MEMBERSHIP", f"{action} {name}")
        control.audit(db, "operator", "MEMBERSHIP", f"P{pid} {action} {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["grant", "revoke", "list"])
    parser.add_argument("project", type=int, nargs="?")
    parser.add_argument("account", nargs="?")
    args = parser.parse_args()
    engine = connect()
    try:
        if args.action == "list":
            with engine.connect() as db:
                for pid, account in db.execute(
                    select(projects.c.id, members.c.account)
                    .outerjoin(members, projects.c.id == members.c.project_id)
                    .order_by(projects.c.id, members.c.account)
                ):
                    print(pid, account or "(unassigned)")
        else:
            manage(engine, args.action, args.project, args.account)
            print("Project membership updated.")
    except ValueError as exc:
        parser.error(str(exc))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
