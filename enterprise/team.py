"""Append-only revision discussions on the signed-in team workspace."""

from pydantic import Field
from sqlalchemy import select

from designer import records
from designer.models import Form
from planner.control import Rule


class Comment(Form):
    text: str = Field(min_length=3, max_length=600)


def comment(engine, user, pid, number, payload):
    with engine.begin() as db:
        latest = db.execute(
            select(records.projects.c.latest).where(records.projects.c.id == pid).with_for_update()
        ).scalar()
        if latest != number:
            raise Rule(409, "Only the current revision accepts comments. Refresh the project.")
        records.log(db, pid, number, user["name"], "COMMENT", payload.text)
    return records.read(engine, pid, number)


def compare(current, prior):
    changes = []
    for key, now in current["summary"].items():
        before = prior["summary"][key]
        if now != before:
            changes.append(dict(metric=key, previous=before, current=now))

    def values(record):
        return {
            (s["name"], a["department"]): (a["subnet"], a["vlan"], a.get("v6", {}).get("prefix", ""))
            for s in record["output"]["sites"]
            for a in s["allocations"]
        }

    for key, label in [
        ("ipv6", "IPv6 parent"),
        ("reserved6", "IPv6 exclusions"),
        ("edge_pair", "Paired routers"),
        ("series", "Equipment series"),
        ("backup", "WAN backup"),
        ("dhcp_servers", "DHCP relay destinations"),
    ]:
        old, new = prior["payload"].get(key), current["payload"].get(key)
        if old != new:
            changes.append(dict(metric=label, previous=str(old or "Off"), current=str(new or "Off")))
    for k, new in current["payload"].get("equipment", {}).items():
        old = prior["payload"].get("equipment", {}).get(k)
        if old != new:
            changes.append(
                dict(
                    metric=k.replace("_", " ").capitalize(),
                    previous=str(old or "Default"),
                    current=str(new or "Default"),
                )
            )
    for i, site in enumerate(current["payload"]["sites"]):
        oldsites = prior["payload"]["sites"]
        if i < len(oldsites):
            for key, value in site.get("fabric", {}).items():
                old = oldsites[i].get("fabric", {}).get(key)
                if value != old:
                    changes.append(
                        dict(
                            metric=site["name"] + " · " + key,
                            previous=str(old or "Default"),
                            current=str(value),
                        )
                    )
    a, b = values(prior), values(current)
    for key in sorted(a.keys() | b.keys()):

        def fmt(data):
            return (
                f"{data[key][0]} · VLAN {data[key][1]} {data[key][2]}".strip()
                if key in data
                else "Absent"
            )

        if a.get(key) != b.get(key):
            changes.append(dict(metric=" / ".join(key), previous=fmt(a), current=fmt(b)))
    return changes
