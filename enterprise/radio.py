"""Bounded radio capacity planning and optional placement comparison."""

from math import ceil

from pydantic import Field

from designer.hardware import grow
from designer.models import Form
from enterprise.models import Project
from enterprise.physical import predict


class Study(Form):
    project: Project
    site: int = Field(ge=1, le=12)


def load(office):
    rules = office.physical
    clients = sum(
        grow(i.count, office.growth) for d in office.departments for i in d.items if i.kind == "wireless"
    )
    active = ceil(clients * rules.active_percent / 100)
    demand = round(active * rules.client_mbps, 3)
    count = ceil(demand / rules.ap_goodput) if rules.ap_goodput else 0
    return dict(active=active, peak=demand, per_ap=rules.ap_goodput, needed=count)


def study(site, office):
    points = site["floor"]
    if not points or len(points) > 12:
        raise ValueError("Use a measured floor with one to twelve access points for placement search.")
    rules = office.physical

    def score(r):
        return (r["usable"], r["coverage"], r["overlap"], r["weakest"])

    # Shortlist a move on a small grid before comparing finalists on the full grid.
    initial = site["rf"]
    shortlist = []
    for i, ap in enumerate(points):
        dx = office.length / 10
        dy = office.width / 10
        for ax, ay in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1)):
            x, y = round(ap["x"] + dx * ax, 2), round(ap["y"] + dy * ay, 2)
            if not (0 < x < office.length and 0 < y < office.width):
                continue
            run = ceil(1.1 * (abs(x - rules.rack_x) + abs(y - rules.rack_y) + rules.drop))
            if run > 90 or any(p["x"] == x and p["y"] == y for p in points):
                continue
            candidate = [*points[:i], dict(ap=i + 1, x=x, y=y), *points[i + 1 :]]
            shortlist.append((score(predict(candidate, office, True)), candidate, i, run))
    best = initial
    move = None
    for _, candidate, i, run in sorted(shortlist, key=lambda s: s[0], reverse=True)[:6]:
        result = predict(candidate, office)
        if (
            score(result) > score(best)
            and result["usable"] > initial["usable"]
            and result["coverage"] >= initial["coverage"]
        ):
            best = result
            move = dict(**candidate[i], cable_m=run)
    return dict(
        tested=len(shortlist),
        move=move,
        before=initial["usable"],
        after=best["usable"],
        before_overlap=initial["overlap"],
        after_overlap=best["overlap"],
    )
