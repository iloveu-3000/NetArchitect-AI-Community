"""Recheck the assembled network as a whole before generating the handover."""

from ipaddress import IPv4Address, IPv4Network
from itertools import combinations

from enterprise.backbone import extra_checks


def inspect(plan, doc):
    checks = []

    def check(scope, name, ok, detail):
        checks.append(dict(scope=scope, name=name, passed=bool(ok), detail=detail))

    parent = IPv4Network(doc.block)
    protected = [IPv4Network(n) for n in plan["protected"]]
    networks = [IPv4Network(a["subnet"]) for s in plan["sites"] for a in s["allocations"]]
    networks += [IPv4Network(s["transit"]) for s in plan["sites"] if s.get("transit")]
    networks += [IPv4Network(e["cidr"]) for e in plan["links"]]
    check(
        "Company",
        "Address separation",
        all(n.subnet_of(parent) for n in networks)
        and not any(a.overlaps(b) for a, b in combinations(networks, 2))
        and not any(n.overlaps(p) for n in networks for p in protected),
        f"{len(networks)} LAN and WAN networks, {len(protected)} protected ranges",
    )
    for site, office in zip(plan["sites"], doc.sites, strict=True):
        hw, scope = site["hardware"], site["name"]
        vlans = [row["vlan"] for row in site["allocations"]]
        check(
            scope,
            "VLAN exclusions",
            not set(vlans).intersection(office.avoid_vlans) and len(set(vlans)) == len(vlans),
            f"{len(vlans)} assigned, {len(office.avoid_vlans)} excluded",
        )
        check(
            scope,
            "Switch and PoE limits",
            all(len(b["ports"]) <= hw["width"] and b["required"] <= hw["budget"] for b in hw["boxes"]),
            f"{hw['ports']} ports, {hw['required']} W with reserve",
        )
        for row in site["allocations"]:
            net, pool = IPv4Network(row["subnet"]), row["dhcp"]
            occupied = pool["excluded"]
            ok = row["first_usable"] == str(net[1]) and occupied[0] == str(net[1])
            ok &= IPv4Address(occupied[1]) <= net[-2]
            if pool["dhcp_start"]:
                first, last = IPv4Address(pool["dhcp_start"]), IPv4Address(pool["dhcp_end"])
                ok &= first == IPv4Address(occupied[1]) + 1 and last == net[-2] and first <= last
                ok &= int(last) - int(first) + 1 >= pool["dynamic_clients"]
            else:
                ok &= pool["dynamic_clients"] == 0
            check(
                scope,
                f"VLAN {row['vlan']} addressing",
                ok,
                f"{net} · {row['required_ips']} required · {row['usable_addresses']} usable",
            )
        for name, result in site["checks"].items():
            check(scope, name, result, "Generated design only")
    check(
        "Company",
        "Equipment arithmetic",
        round(sum(row["qty"] * row["unit"] for s in plan["sites"] for row in s["hardware"]["bom"]), 2)
        == plan["summary"]["cost"],
        f"SGD {plan['summary']['cost']:,.2f}",
    )
    return checks + extra_checks(plan, doc)
