"""Dual-stack planning and first-hop redundancy checks. No device connections."""

from ipaddress import IPv4Address, IPv4Network, IPv6Network
from itertools import combinations


def prefixes(plan, doc):
    if not doc.ipv6:
        if doc.reserved6:
            raise ValueError("Enter the IPv6 parent for the excluded prefixes.")
        return
    try:
        parent, *excluded = [IPv6Network(p) for p in [doc.ipv6, *doc.reserved6] if "%" not in p]
        if len(excluded) != len(doc.reserved6):
            raise ValueError
    except ValueError:
        raise ValueError("Use aligned IPv6 prefixes without scope IDs.") from None
    if not (
        32 <= parent.prefixlen <= 56
        and any(parent.subnet_of(IPv6Network(p)) for p in ("2000::/3", "fd00::/8"))
    ):
        raise ValueError("Use a delegated unicast or locally assigned ULA IPv6 /32 to /56.")
    if any(not n.subnet_of(parent) for n in excluded) or any(
        a.overlaps(b) for a, b in combinations(excluded, 2)
    ):
        raise ValueError("IPv6 exclusions must be distinct, non-overlapping and inside the parent.")
    # Jump across exclusions in constant space even for very large aggregates.
    cursor = int(parent.network_address)

    def take():
        nonlocal cursor
        unit = 1 << 72
        for block in sorted(excluded):
            if cursor <= int(block.broadcast_address) and cursor + unit > int(block.network_address):
                cursor = (int(block.broadcast_address) // unit + 1) * unit
        if cursor > int(parent.broadcast_address):
            raise ValueError("Need a free IPv6 /56 per site and one more for WAN links when present.")
        cursor += unit
        return IPv6Network((cursor - unit, 56))

    plan["ipv6"] = str(parent)
    for site in plan["sites"]:
        block = take()
        site["ipv6"] = str(block)
        for row, lan in zip(
            sorted(site["allocations"], key=lambda r: r["vlan"]), block.subnets(new_prefix=64)
        ):
            row["v6"] = dict(
                prefix=str(lan),
                r1=str(lan[1]),
                r2=str(lan[2]) if doc.edge_pair else "",
                use="Hold for guest firewall review"
                if row["isolated"]
                else "Static management"
                if row["infra"]
                else "SLAAC with RA",
            )
    if plan["links"]:
        block = take()
        plan["wan6"] = str(block)
        for i, link in enumerate(plan["links"], 1):
            net = IPv6Network((int(block.network_address) + i * 2, 127))
            link["v6"] = dict(prefix=str(net), r1=str(net[0]), r2=str(net[1]), use="Point-to-point")
        if doc.edge_pair:
            for i, site in enumerate(plan["sites"], len(plan["links"]) + 1):
                cross = IPv6Network((int(block.network_address) + i * 2, 127))
                site["cross6"] = dict(prefix=str(cross), r1=str(cross[0]), r2=str(cross[1]))
    plan["warnings"].append(
        "IPv6 allocation only. Verify ownership, DNS, RA lifetimes, ICMPv6, routing and equivalent firewall controls before activation. Guest IPv6 stays on hold."
    )
    if parent.subnet_of(IPv6Network("fd00::/8")):
        plan["warnings"].append(
            "ULA addresses require private routing and do not provide public IPv6 Internet access."
        )
    if parent.overlaps(IPv6Network("2001:db8::/32")) or parent.overlaps(IPv6Network("3fff::/20")):
        plan["warnings"].append("Documentation-only IPv6 space. Replace before use outside a lab.")


def extra_checks(plan, doc):
    checks = []
    if doc.ipv6:
        parent = IPv6Network(doc.ipv6)
        nets = []
        valid = True
        for site in plan["sites"]:
            if doc.edge_pair and plan["links"]:
                cross = site["cross6"]
                net = IPv6Network(cross["prefix"])
                valid &= net.prefixlen == 127 and net.subnet_of(IPv6Network(plan["wan6"]))
                valid &= (str(net[0]), str(net[1])) == (cross["r1"], cross["r2"])
                nets.append(net)
            for row in site["allocations"]:
                net = IPv6Network(row["v6"]["prefix"])
                valid &= net.prefixlen == 64 and net.subnet_of(IPv6Network(site["ipv6"]))
                valid &= row["v6"]["r1"] == str(net[1]) and row["v6"]["r2"] == (
                    str(net[2]) if doc.edge_pair else ""
                )
                nets.append(net)
        for link in plan["links"]:
            net = IPv6Network(link["v6"]["prefix"])
            valid &= net.prefixlen == 127 and net.subnet_of(IPv6Network(plan["wan6"]))
            valid &= (link["v6"]["r1"], link["v6"]["r2"]) == (str(net[0]), str(net[1]))
            nets.append(net)
        valid &= all(
            n.subnet_of(parent) and all(not n.overlaps(IPv6Network(p)) for p in doc.reserved6)
            for n in nets
        )
        valid &= not any(a.overlaps(b) for a, b in combinations(nets, 2))
        checks.append(
            dict(
                scope="Company",
                name="IPv6 separation and interface addresses",
                passed=valid,
                detail=f"{len(nets)} allocations inside {parent}",
            )
        )
    if doc.edge_pair:
        for s in plan["sites"]:
            idx = s["index"]
            cfg = [s["configs"].get(f"S{idx}-R{r}.cfg", "") for r in (1, 2)]
            ok = s["hardware"]["bom"][0]["qty"] == 2 and "ip dhcp pool" not in cfg[1]
            if plan["links"]:
                crosslink = IPv4Network(s["transit"])
                for role in (1, 2):
                    reference = s["configs"].get(f"S{idx}-R{role}-OSPF-reference.cfg", "")
                    ok &= (
                        f"interface GigabitEthernet0/1\n ip address {crosslink[role]} 255.255.255.252\n ip ospf cost 5\n"
                        in reference
                    )
                    peers = [link for link in plan["links"] if idx in (link["hub"], link["spoke"])]
                    paths = [link for link in peers if link["cost"] == (10 if role == 1 else 100)]
                    ok &= len(paths) == (len(plan["sites"]) - 1 if idx == 1 else 1)
                    ok &= reference.count("\ninterface Tunnel") == len(paths)
                    for link in paths:
                        ip = link["left"] if idx == 1 else link["right"]
                        ok &= (
                            f"interface Tunnel{link['id']}\n ip address {ip} 255.255.255.252\n ip ospf cost {link['cost']}\n"
                            in reference
                        )
            for row in s["allocations"]:
                net = IPv4Network(row["subnet"])
                tag = row["vlan"]
                ok &= (
                    row["edges"] == [str(net[2]), str(net[3])]
                    and IPv4Address(row["dhcp"]["excluded"][1]) >= net[3]
                )
                for role, txt in enumerate(cfg):
                    part = txt.partition(f"interface GigabitEthernet0/0.{tag}\n")[2].partition(" exit\n")[
                        0
                    ]
                    ok &= (
                        f" ip address {net[role + 2]} {net.netmask}\n" in part
                        and f" standby {tag} ip {net[1]}\n" in part
                    )
                    ok &= f" standby {tag} priority {110 - role * 10}\n" in part
                    if doc.dhcp_servers and row["dhcp"]["dhcp_start"]:
                        ok &= all(f" ip helper-address {host}\n" in part for host in doc.dhcp_servers)
                        ok &= "ip dhcp pool" not in txt
                    if row["isolated"]:
                        ok &= f" ip access-group OUTBOUND_{tag} in\n" in part
                if row["infra"]:
                    ok &= all(
                        net[3] < IPv4Address(m["ip"]) <= net[-2] for m in s["hardware"]["management"]
                    )
            checks.append(
                dict(
                    scope=s["name"],
                    name="HSRPv2 pair and DHCP ownership",
                    passed=ok,
                    detail="Virtual gateway first, R1 and R2 next. "
                    + ("Both relay to external DHCP." if doc.dhcp_servers else "R1 alone serves leases."),
                )
            )
    return checks
