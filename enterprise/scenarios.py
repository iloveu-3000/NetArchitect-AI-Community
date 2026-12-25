"""Reproducible fictitious inventories for practice, regression and benchmarking."""

import argparse
from pathlib import Path

from enterprise.models import Project

# Group, cases, wired desks, wireless devices, handsets, powered devices, guest devices, unit
GROUPS = [
    ("Small office", 20, 5, 5, 3, 0, 3, "Sales"),
    ("Regional office", 20, 45, 40, 25, 4, 12, "Operations"),
    ("Branch network", 15, 15, 12, 6, 1, 5, "Service desk"),
    ("School", 10, 24, 120, 4, 3, 22, "Classrooms"),
    ("Hotel", 10, 12, 155, 25, 8, 65, "Rooms"),
    ("Warehouse", 10, 11, 35, 4, 19, 3, "Dispatch"),
    ("Clinic", 5, 32, 12, 21, 2, 7, "Reception"),
    ("Campus", 10, 108, 150, 42, 9, 30, "Engineering"),
]


def build(number):
    if not 1 <= number <= 100:
        raise ValueError("Choose 1 to 100.")
    variant = number - 1
    for title, size, wired, wifi, phones, powered, guest, unit in GROUPS:
        if variant < size:
            break
        variant -= size
    n = 2 + variant % 4 if title == "Branch network" else 2 if title == "Campus" else 1
    paired = title == "Campus" or (title != "Small office" and variant % 3 == 1)
    sites = []
    for i in range(n):

        def item(name, kind, count, watts=0):
            return dict(name=name, kind=kind, count=count, watts=watts)

        staff = [
            item("Computers", "wired", wired + variant + i),
            item("Tablets", "wireless", wifi + 3 * i + variant),
            item("Phones", "phone", phones + i, 7 + variant % 6),
            item("Printers", "printer", 1 + variant % 3),
        ]
        departments = [
            dict(name=unit, items=staff, vlan=120),
            dict(name="Visitors", isolated=True, items=[item("Guest WiFi", "wireless", guest + i)]),
        ]
        if powered:
            departments.append(
                dict(name="Facilities", items=[item("Cameras", "powered", powered + variant % 4, 13)])
            )
        mode = "branch" if not paired else "campus" if title == "Campus" and not i else "collapsed"
        sites.append(
            dict(
                name=f"Office {i + 1}",
                physical={"rack_u": 42 if title == "Campus" else 18},
                growth=[0, 12.5, 20, 25, 35][variant % 5],
                mbps=400 if not i else 100,
                fabric=dict(mode=mode),
                departments=departments,
                avoid_vlans=[105, 110 + variant % 5],
                length=20 + variant % 4 * 3,
                width=12 + i,
            )
        )
    juniper = number % 4 == 0
    return Project.model_validate(
        dict(
            customer=f"Fictional {title} {number}",
            name=f"{title} plan {number}",
            block=f"10.{number}.0.0/16",
            sites=sites,
            reserved=[f"10.{number}.200.0/24"],
            dns=[f"10.{number}.255.53" if number % 2 else "1.1.1.1"],
            ipv6=f"fd42:{number:x}::/48" if number % 2 == 0 or paired else "",
            edge_pair=paired,
            backup=n > 1 and variant % 2 == 0,
            dhcp_servers=[f"10.{number}.255.8", f"10.{number}.255.9"] if paired else [],
            equipment=dict(edge="C8300-1N1S-6T", ap="U6-Pro", firewall="FG-70G" if paired else ""),
            vendor="Juniper" if juniper else "Cisco",
            series="EX3400" if juniper else "4G",
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("number", type=int, choices=range(1, 101), metavar="1..100")
    parser.add_argument("out", type=Path)
    a = parser.parse_args()
    with a.out.open("x", encoding="utf8") as f:
        f.write(build(a.number).model_dump_json(indent=2))
