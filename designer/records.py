"""Save immutable inputs and outputs, with optimistic revision checks."""

import json
import time

from sqlalchemy import (
    Column,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    and_,
    desc,
    insert,
    select,
    update,
)

from planner.control import Rule

schema = MetaData()
projects = Table(
    "design_projects",
    schema,
    Column("id", Integer, primary_key=True),
    Column("latest", Integer, nullable=False),
)
members = Table(
    "design_members",
    schema,
    Column("project_id", Integer, primary_key=True),
    Column("account", String(32), primary_key=True),
)
settings = Table("design_settings", schema, Column("flag", String(32), primary_key=True))
versions = Table(
    "design_revisions",
    schema,
    Column("project_id", Integer, primary_key=True),
    Column("number", Integer, primary_key=True),
    Column("created", Float, nullable=False),
    Column("name", String(70)),
    Column("customer", String(70)),
    Column("summary", Text),
    Column("payload", Text),
    Column("output", Text),
    Column("status", String(32)),
    Column("author", String(32)),
    Column("reviewer", String(32)),
    Column("trial", Text),
)
events = Table(
    "design_events",
    schema,
    Column("id", Integer, primary_key=True),
    Column("project_id", Integer),
    Column("number", Integer),
    Column("at", Float),
    Column("actor", String(32)),
    Column("status", String(32)),
    Column("note", Text),
)


def match(table, pid, number):
    return and_(table.c.project_id == pid, table.c.number == number)


def log(db, pid, number, who, status, note):
    db.execute(
        insert(events).values(
            project_id=pid, number=number, at=time.time(), actor=who, status=status, note=note
        )
    )


def save(engine, request, plan, actor="local", restricted=False):
    pid, previous, doc = request.project_id, request.previous, request.project
    with engine.begin() as db:
        if pid is None:
            if previous:
                raise Rule(409, "A new project starts at revision 1.")
            pid = db.execute(insert(projects).values(latest=1)).inserted_primary_key[0]
            if restricted:
                db.execute(insert(members).values(project_id=pid, account=actor))
        else:
            blocked = select(versions.c.project_id).where(
                match(versions, pid, previous), versions.c.status.in_(["IN REVIEW", "RUNNING"])
            )
            changed = db.execute(
                update(projects)
                .where(projects.c.id == pid, projects.c.latest == previous, ~blocked.exists())
                .values(latest=previous + 1)
            )
            if changed.rowcount != 1:
                raise Rule(409, "The revision changed or is under review. Reopen the project first.")
        number = previous + 1
        db.execute(
            insert(versions).values(
                project_id=pid,
                number=number,
                created=time.time(),
                status="DRAFT",
                name=doc.name,
                customer=doc.customer,
                summary=json.dumps(plan["summary"]),
                payload=doc.model_dump_json(),
                output=json.dumps(plan),
            )
        )
        log(db, pid, number, actor, "DRAFT", "Saved the requirements and calculated plan.")
    return read(engine, pid, number)


def listing(engine, pid=None, actor=None):
    v = versions.c
    query = select(v.project_id, v.number, v.created, v.name, v.customer, v.summary, v.status)
    if actor is not None:
        query = query.where(
            v.project_id.in_(select(members.c.project_id).where(members.c.account == actor))
        )
    if pid is None:
        query = query.join(projects, match(versions, projects.c.id, projects.c.latest))
    else:
        query = query.where(v.project_id == pid)
    with engine.connect() as db:
        return [
            dict(r, summary=json.loads(r["summary"]))
            for r in db.execute(query.order_by(desc(v.created))).mappings()
        ]


def read(engine, pid, number):
    with engine.connect() as db:
        row = db.execute(select(versions).where(match(versions, pid, number))).mappings().first()
        if not row:
            raise Rule(404, "Project revision unavailable.")
        item = dict(row)
        for field in ("summary", "payload", "output", "trial"):
            if item[field]:
                item[field] = json.loads(item[field])
        item["events"] = [
            dict(r)
            for r in db.execute(
                select(events).where(match(events, pid, number)).order_by(events.c.id)
            ).mappings()
        ]
    return dict(item, history=listing(engine, pid))


def transition(engine, item, who, status, note, **values):
    pid, number = item["project_id"], item["number"]
    with engine.begin() as db:
        latest = select(projects.c.id).where(projects.c.id == pid, projects.c.latest == number)
        changed = db.execute(
            update(versions)
            .where(match(versions, pid, number), versions.c.status == item["status"], latest.exists())
            .values(status=status, **values)
        )
        if changed.rowcount != 1:
            raise Rule(409, "This is no longer the current state. Refresh before continuing.")
        log(db, pid, number, who, status, note)
    return read(engine, pid, number)
