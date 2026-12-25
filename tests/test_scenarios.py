"""Independent integer and interval checks across 100 complete company plans."""

from decimal import Decimal
from ipaddress import ip_address, ip_network
from itertools import combinations

import pytest

from enterprise.planning import plan_project
from enterprise.scenarios import build


@pytest.mark.parametrize("number", range(1, 101))
def test_inventory(number):
    project = build(number)
    plan = plan_project(project)
    assert not plan["errors"], plan["errors"][:3]
    assert not plan["simulation"]["counts"].get("Blocked")
    total = forecast = 0
    cost = Decimal(0)
    networks = [ip_network(r) for r in project.reserved]
    networks.extend(ip_network(link["cidr"]) for link in plan["links"])
    ipv6 = [ip_network(link["v6"]["prefix"]) for link in plan["links"] if "v6" in link]
    for inp, s in zip(project.sites, plan["sites"], strict=True):

        def grow(n):
            return (n * (1000 + int(inp.growth * 10)) + 999) // 1000

        hw = s["hardware"]
        if s.get("transit"):
            networks.append(ip_network(s["transit"]))
        if s.get("cross6"):
            ipv6.append(ip_network(s["cross6"]["prefix"]))
        rows = s["allocations"]
        assert len({a["vlan"] for a in rows}) == len(rows)
        assert not {a["vlan"] for a in rows}.intersection(inp.avoid_vlans)
        networks.extend(ip_network(a["subnet"]) for a in rows)
        ipv6.extend(ip_network(a["v6"]["prefix"]) for a in rows if "v6" in a)
        ports = hw["aps"]
        watts = hw["aps"] * 16
        for department in inp.departments:
            a = next(a for a in rows if a["department"] == department.name)
            if department.vlan:
                assert department.vlan == a["vlan"]
            total += sum(g.count for g in department.items)
            n = sum(grow(g.count) for g in department.items)
            forecast += n
            ports += sum(grow(g.count) for g in department.items if g.kind != "wireless")
            watts += sum(grow(g.count) * g.watts for g in department.items)
            clients = n - sum(grow(g.count) for g in department.items if g.kind == "printer")
            mask = ip_network(a["subnet"])
            required = n + (3 if project.edge_pair else 1)
            assert a["planned_devices"] == n and required == a["required_ips"]
            assert mask.num_addresses == 1 << (required + 1).bit_length()
            pool = a["dhcp"]
            assert pool["dynamic_clients"] == clients
            assert ip_address(pool["dhcp_end"]) == mask[-2]
            assert ip_address(pool["dhcp_start"]) == mask[required - clients + 1]
            assert int(ip_address(pool["dhcp_end"])) - int(ip_address(pool["dhcp_start"])) + 1 >= clients
        assert ports == sum(len(b["ports"]) for b in hw["boxes"])
        assert watts == sum(b["watts"] for b in hw["boxes"])
        for b in hw["boxes"]:
            assert (
                b["required"]
                == (b["watts"] * (100 + project.catalog.reserve) + 99) // 100
                <= hw["budget"]
            )
            assert len(b["ports"]) <= hw["width"]
        cost += sum(Decimal(str(row["unit"])) * row["qty"] for row in hw["bom"])
    for family, parent in [(networks, project.block), (ipv6, project.ipv6)]:
        assert all(net.subnet_of(ip_network(parent)) for net in family)
        assert not any(a.overlaps(b) for a, b in combinations(family, 2))
    assert not any(
        ip_address(host) in net for net in networks for host in [*project.dns, *project.dhcp_servers]
    )
    assert total == plan["summary"]["devices"]
    assert forecast == plan["summary"]["forecast"]
    assert cost == Decimal(str(plan["summary"]["cost"]))


@pytest.mark.parametrize(
    "case", ["address space", "vlan", "budget", "switches", "DNS", "edge", "overlap", "wireless", "rack"]
)
def test_unsuitable_projects(case):
    d = build(98)
    if case == "address space":
        d.block = "10.98.0.0/28"
        d.reserved = []
    if case == "vlan":
        d.sites[0].departments[1].vlan = 120
    if case == "budget":
        d.budget = 1
    if case == "switches":
        d.sites[0].departments[0].items[0].count = 1000
    if case == "rack":
        d.sites[0].physical.rack_u = 18
    if case == "DNS":
        d.dns = []
    if case == "edge":
        d.edge_pair = False
    if case == "overlap":
        d.reserved.append("10.98.200.0/25")
    if case == "wireless":
        d.sites[0].physical.band = "6"
    try:
        plan = plan_project(d)
    except ValueError as exc:
        assert str(exc)
    else:
        assert plan["errors"] and any(not r["passed"] for r in plan["audit"])
