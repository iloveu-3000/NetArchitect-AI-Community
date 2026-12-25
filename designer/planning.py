"""Allocate site space first, then reuse the course's per-LAN engine."""

from ipaddress import IPv4Address, IPv4Network
from math import ceil, log2

from designer.advisor import advise
from designer.hardware import grow, hardware
from designer.render import render_site, verify
from planner.addressing import calculate_demand, calculate_subnet, choose_prefix
from planner.lan import plan_lan
from planner.vlsm import _unallocated


def network(block):
    try:
        if "/" not in block or not block.split("/")[1].isdigit():
            raise ValueError
        value = IPv4Network(block)
    except ValueError:
        raise ValueError(
            f"Use an aligned IPv4 block. Check {block or 'the empty address field'}."
        ) from None
    if not any(
        value.subnet_of(IPv4Network(p)) for p in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ):
        raise ValueError(f"{block} is outside the supported private IPv4 ranges.")
    return value


def check_unique(labels, what):
    if len(set(x.casefold() for x in labels)) != len(labels):
        raise ValueError(f"Use distinct {what} names.")


def prepare(site, catalog, limits=(370, 740), paired=False):
    check_unique(
        [d.name for d in site.departments] + ["Infrastructure"], "department (Infrastructure is reserved)"
    )
    hw = hardware(site, catalog, limits, paired)
    hw["backbone"] = site.fabric.nodes() if hasattr(site, "fabric") else []
    used = (
        {d.vlan for d in site.departments if d.vlan}
        | set(site.avoid_vlans)
        | {999, 1002, 1003, 1004, 1005}
    )
    mgmt = next(n for n in [99, *range(2, 4095)] if n not in used)
    groups = []
    for d in site.departments:
        check_unique([i.name for i in d.items], f"{d.name} device group")
        # Round once per group, exactly as in the physical port and wireless forecasts.
        # LAN sizing receives the forecast directly so it must not apply growth again.
        printers = sum(grow(i.count, site.growth) for i in d.items if i.kind == "printer")
        count = sum(grow(i.count, site.growth) for i in d.items)
        row = dict(
            department=d.name,
            devices={"printers": printers, "clients": count - printers},
            static_printer_count=printers,
            growth_percent=0,
        )
        if d.vlan:
            row["new_vlan"] = d.vlan
        groups.append(row)
    groups.append(
        dict(
            department="Infrastructure",
            new_vlan=mgmt,
            growth_percent=0,
            devices={"managed": hw["aps"] + hw["count"] + len(hw["backbone"])},
        )
    )
    size = 0
    for row in groups:
        demand = calculate_demand(
            sum(row["devices"].values()), row.get("growth_percent", site.growth), 3 if paired else 1
        )
        size += 2 ** (32 - choose_prefix(demand["required_ips"]))
    return hw, groups, 32 - ceil(log2(size))


def site_plan(project, site, data, idx, block, reserved):
    hw, groups, _ = data
    paired = getattr(project, "edge_pair", False)
    avoid = sorted(set(site.avoid_vlans) | {1, 999, 1002, 1003, 1004, 1005})
    plan = plan_lan(
        dict(
            departments=groups,
            proposed_assumptions=dict(
                available_block=str(block),
                growth_percent=site.growth,
                gateway_count=3 if paired else 1,
                vlan_candidates=list(range(110, 991, 10)) + list(range(2, 999)),
            ),
            lab_baseline=dict(
                existing_vlans=avoid, existing_subnets=[str(r) for r in reserved if r.overlaps(block)]
            ),
        )
    )
    info = {d.name: d for d in site.departments}
    allocations = plan["allocations"]
    for row in allocations:
        if paired:
            subnet = network(row["subnet"])
            row["edges"] = [str(subnet[2]), str(subnet[3])]
        d = info.get(row["department"])
        if d is not None:
            row["current_devices"] = sum(i.count for i in d.items)
            row["growth_percent"] = site.growth
            row["extra_devices"] = row["planned_devices"] - row["current_devices"]
        row["infra"] = d is None
        row["isolated"] = bool(d and d.isolated)
        row["wifi"] = bool(d and any(i.kind == "wireless" for i in d.items))
        if d is None:
            a = IPv4Address(row["first_usable"])
            row["dhcp"].update(
                dhcp_start=None,
                dhcp_end=None,
                dynamic_clients=0,
                lease_capacity=0,
                spare_leases=0,
                excluded=[str(a), row["last_usable"]],
            )
            if paired:
                a += 2
            hw["management"] = [
                {"name": f"S{idx}-SW{k}", "ip": str(a + k)} for k in range(1, hw["count"] + 1)
            ]
            hw["management"] += [
                {"name": f"AP {k}", "ip": str(a + hw["count"] + k)} for k in range(1, hw["aps"] + 1)
            ]
            hw["management"] += [
                dict(name=f"S{idx}-{key}", ip=str(a + hw["count"] + hw["aps"] + j))
                for j, key in enumerate(hw["backbone"], 1)
            ]
    hw["vlans"] = {a["department"]: a["vlan"] for a in allocations}
    for box in hw["boxes"]:
        for port in box["ports"]:
            port["vlan"] = hw["vlans"][port["department"]]
    result = dict(
        paired=paired,
        relays=getattr(project, "dhcp_servers", []),
        index=idx,
        name=site.name,
        block=str(block),
        growth=site.growth,
        hardware=hw,
        allocations=allocations,
        free=plan["unallocated"],
    )
    dns = getattr(project, "dns", [])  # Version 2 briefs have no DNS field.
    result["configs"] = render_site(result, str(network(project.block)), dns)
    result["checks"] = verify(result, dns)
    return result


def design(project):
    parent = network(project.block)
    check_unique([s.name for s in project.sites], "site")
    reserved = [network(n) for n in project.reserved]
    if any(not r.subnet_of(parent) for r in reserved):
        raise ValueError("Every reserved subnet must be within the company block.")
    if any(r.overlaps(x) for i, r in enumerate(reserved) for x in reserved[:i]):
        raise ValueError("Reservation ranges overlap. List each occupied range once.")
    prepared, assigned = {}, {}
    for i, s in enumerate(project.sites):
        try:
            prepared[i] = prepare(
                s,
                project.catalog,
                project.power_limits() if hasattr(project, "power_limits") else (370, 740),
                getattr(project, "edge_pair", False),
            )
            if s.block:
                net = network(s.block)
                if not net.subnet_of(parent):
                    raise ValueError(f"{net} is outside {parent}.")
                if any(net.overlaps(other) for other in assigned.values()):
                    raise ValueError(f"{net} overlaps another site's address space.")
                assigned[i] = net
        except ValueError as e:
            raise ValueError(f"{s.name} · {e}") from None
    for i in sorted(prepared, key=lambda j: prepared[j][2]):
        if i not in assigned:
            prefix = prepared[i][2]
            try:
                calc = calculate_subnet(
                    2 ** (32 - prefix) - 2, str(parent), [str(n) for n in [*reserved, *assigned.values()]]
                )
                assigned[i] = network(calc["subnet"])
            except ValueError as e:
                raise ValueError(
                    f"{project.sites[i].name} needs a free /{prefix}. Expand the company block. {e}"
                ) from None
    sites = []
    for i, s in enumerate(project.sites):
        try:
            sites.append(site_plan(project, s, prepared[i], i + 1, assigned[i], reserved))
        except ValueError as e:
            raise ValueError(f"{s.name} · {e}") from None
    users = [a for site in sites for a in site["allocations"] if not a["infra"]]
    summary = dict(
        sites=len(sites),
        departments=len(users),
        devices=sum(a["current_devices"] for a in users),
        forecast=sum(a["planned_devices"] for a in users),
        switches=sum(s["hardware"]["count"] for s in sites),
        aps=sum(s["hardware"]["aps"] for s in sites),
        cost=round(sum(s["hardware"]["total"] for s in sites), 2),
    )
    errors = [s["name"] + " · " + name for s in sites for name, ok in s["checks"].items() if not ok]
    if project.budget and summary["cost"] > project.budget:
        errors.append(f"Equipment exceeds the budget by SGD {summary['cost'] - project.budget:,.2f}.")
    warnings = [
        "Verify inventory, equipment, cabling and device syntax before deployment.",
        "WAN, DNS, firewall, internet reachability and failover require a separate service design.",
    ]
    if summary["aps"]:
        warnings.append(
            "AP counts use client density. Confirm floor coverage and channel placement on site."
        )
    if len(sites) > 1:
        warnings.append(
            "Sites have distinct address blocks. No inter-site circuits or routing have been provisioned."
        )
    return dict(
        summary=summary,
        sites=sites,
        errors=errors,
        warnings=warnings,
        free=_unallocated(str(parent), [str(n) for n in [*reserved, *assigned.values()]]),
        advice=advise(project, sites, summary),
    )
