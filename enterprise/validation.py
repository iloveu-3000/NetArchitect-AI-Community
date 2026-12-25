"""Offline forwarding model for the planner's own structured IOS and Junos drafts."""

from collections import Counter
from heapq import heappop, heappush
from ipaddress import IPv4Address, IPv4Network

from enterprise import field


def sections(text):
    result = {}
    for line in text.splitlines():
        if not line.startswith(" "):
            key = line
            result[key] = []
        else:
            result.setdefault(key, []).append(line.strip())
    return result


def path(edges, start, end, down=None):
    queue = [(0, [start])]
    seen = set()
    while queue:
        cost, steps = heappop(queue)
        node = steps[-1]
        if node == end:
            return cost, steps
        if node in seen:
            continue
        seen.add(node)
        for link, a, b, weight in edges:
            if link != down and node in (a, b):
                other = b if a == node else a
                if other not in seen:
                    heappush(queue, (cost + weight, [*steps, other]))
    return None, []


def switch_ok(site, box):
    name = f"S{site['index']}-SW{box['id']}"
    files = site["configs"]
    vlans = {r["vlan"] for r in site["allocations"]}
    wifi = {r["vlan"] for r in site["allocations"] if r["wifi"] or r["infra"]}
    n = 2 if site["paired"] or box["id"] < site["hardware"]["count"] else 1
    text = files.get(name + ".set", "")
    if text:

        def members(port, mode, tags):
            head = f"set interfaces {port} unit 0 family ethernet-switching "
            lines = [line[len(head) :] for line in text.splitlines() if line.startswith(head)]
            return "interface-mode " + mode in lines and any(
                line.startswith("vlan members [ ")
                and set(line.split()[3:-1]) == {f"LAN_{v}" for v in tags}
                for line in lines
            )

        if not all(members(f"ge-0/2/{i}", "trunk", vlans) for i in range(n)):
            return False
        for item in box["ports"]:
            port = "ge-0/0/" + str(item["port"] - 1)
            ap = item["kind"] == "ap"
            if (
                not members(port, "trunk" if ap else "access", wifi if ap else {item["vlan"]})
                or (f"set interfaces {port} disable" in text.splitlines()) != item["future"]
            ):
                return False
        return True
    cfg = sections(files.get(name + ".cfg", ""))

    def trunk(port, tags):
        entries = cfg.get("interface GigabitEthernet" + port, [])
        return (
            "switchport mode trunk" in entries
            and "switchport trunk allowed vlan " + ",".join(map(str, sorted(tags))) in entries
        )

    if not all(trunk(f"1/1/{i + 1}", vlans) for i in range(n)):
        return False
    for item in box["ports"]:
        port = f"1/0/{item['port']}"
        entries = cfg.get("interface GigabitEthernet" + port, [])
        if ("shutdown" in entries) != item["future"]:
            return False
        if item["kind"] == "ap":
            if not trunk(port, wifi):
                return False
        elif f"switchport access vlan {item['vlan']}" not in entries:
            return False
    return True


def simulate(doc, plan):
    rows = []

    def add(scope, name, ok, detail):
        rows.append(
            dict(
                scope=scope,
                test=name,
                status="Review" if ok is None else "Pass" if ok else "Blocked",
                detail=detail,
            )
        )

    company = IPv4Network(doc.block)
    edges = []
    routers = {}
    for site in plan["sites"]:
        i = site["index"]
        label = f"S{i}"
        hw = site["hardware"]
        for box in hw["boxes"]:
            add(
                label,
                f"SW{box['id']} VLAN paths",
                switch_ok(site, box),
                f"{len(box['ports'])} assigned ports and all scheduled uplinks",
            )
        scenarios = site["fabric"]["cases"]
        lost = [c["key"] for c in scenarios if c["kind"] == "Link" and (c["split"] or c["unreachable"])]
        count = sum(c["kind"] == "Link" for c in scenarios)
        add(
            label,
            "Single LAN link loss",
            True if not lost else False if site["fabric"]["mode"] != "branch" else None,
            f"{count} modeled cuts · affected links: " + (", ".join(lost) or "none"),
        )
        for role in range(1, 3 if site["paired"] else 2):
            router = f"{label}-R{role}"
            cfg = sections(site["configs"].get(router + ".cfg", ""))
            ospf = (router if site["paired"] else label) + "-OSPF-reference.cfg"
            routers[router] = sections(site["configs"].get(ospf, ""))
            for a in site["allocations"]:
                tag = a["vlan"]
                subnet = IPv4Network(a["subnet"])
                gateway = a["first_usable"]
                target = a["edges"][role - 1] if site["paired"] else gateway
                scope = f"{router} · VLAN {tag}"
                entry = cfg.get(f"interface GigabitEthernet0/0.{tag}", [])
                ok = (
                    f"encapsulation dot1Q {tag}" in entry
                    and f"ip address {target} {subnet.netmask}" in entry
                )
                if site["paired"]:
                    ok &= f"standby {tag} ip {gateway}" in entry
                add(scope, "Gateway", ok, f"{subnet} via {gateway}")
                if a["infra"]:
                    continue
                pool = a["dhcp"]
                if pool["dynamic_clients"]:
                    if site["relays"]:
                        add(
                            scope,
                            "DHCP relay",
                            all(f"ip helper-address {server}" in entry for server in site["relays"]),
                            "Relay targets in draft. Remote leases require separate checks.",
                        )
                    elif role == 1:
                        start, end = pool["dhcp_start"], pool["dhcp_end"]
                        stanza = cfg.get(f"ip dhcp pool USERS_{tag}", [])
                        ok = (
                            f"network {subnet.network_address} {subnet.netmask}" in stanza
                            and f"default-router {gateway}" in stanza
                        )
                        ok &= "ip dhcp excluded-address " + " ".join(pool["excluded"]) in cfg
                        ok &= bool(
                            start
                            and end
                            and int(IPv4Address(end)) - int(IPv4Address(start)) + 1
                            >= pool["dynamic_clients"]
                        )
                        add(scope, "DHCP lease range", ok, f"{start} to {end}")
                if a["isolated"]:
                    acl = f"OUTBOUND_{tag}"
                    rules = cfg.get("ip access-list extended " + acl, [])
                    deny = f"deny ip any {company.network_address} {company.hostmask}"
                    permits = [idx for idx, r in enumerate(rules) if r.startswith("permit ip ")]
                    ok = (
                        f"ip access-group {acl} in" in entry
                        and deny in rules
                        and rules[: rules.index(deny)]
                        == ["permit udp any eq bootpc any eq bootps"]
                        + [
                            f"permit {proto} {subnet.network_address} {subnet.hostmask} host {host} eq domain"
                            for host in doc.dns
                            if IPv4Address(host) in company
                            for proto in ("udp", "tcp")
                        ]
                    )
                    add(
                        scope,
                        "Guest → company (IPv4)",
                        ok,
                        "Company-prefix denial before general permits, with DHCP and specified internal DNS exceptions",
                    )
                    add(
                        scope,
                        "Guest → external (IPv4)",
                        bool(
                            ok
                            and permits
                            and rules[permits[0]]
                            == f"permit ip {subnet.network_address} {subnet.hostmask} any"
                        ),
                        "Outbound ACL only. Internet, NAT and firewall are outside this model.",
                    )
                if plan["links"]:
                    advertised = f"network {subnet.network_address} {subnet.hostmask} area 0" in routers[
                        router
                    ].get("router ospf 10", [])
                    add(
                        scope,
                        "OSPF export",
                        advertised != a["isolated"],
                        "Exclude guest network" if a["isolated"] else "Advertise office network",
                    )
        if site.get("transit"):
            a, b = label + "-R1", label + "-R2"
            net = IPv4Network(site["transit"])
            if all(
                f"ip address {net[r]} 255.255.255.252"
                in routers[node].get("interface GigabitEthernet0/1", [])
                for r, node in enumerate([a, b], 1)
            ):
                edges.append((label, a, b, 5))
        add(
            label,
            "External dependencies",
            None,
            "Verify management access, application policy, firewall, DNS, NAT and physical equipment separately.",
        )
    for link in plan["links"]:
        suffix = "R2" if doc.edge_pair and link["path"] == "Backup" else "R1"
        a, b = "S1-" + suffix, f"S{link['spoke']}-{suffix}"
        name = "Tunnel" + str(link["id"])
        ok = True
        for node, ip in [(a, link["left"]), (b, link["right"])]:
            cfg = routers[node]
            part = cfg.get("interface " + name, [])
            ok &= (
                f"ip address {ip} 255.255.255.252" in part
                and f"ip ospf cost {link['cost']}" in part
                and "ip ospf 10 area 0" in part
                and "no passive-interface " + name in cfg.get("router ospf 10", [])
            )
        add(name, "WAN adjacency settings", ok, f"{a} ↔ {b} · {link['cidr']}")
        if ok:
            edges.append((name, a, b, link["cost"]))
    for link in plan["links"]:
        if link["path"] != "Primary":
            continue
        spoke = link["spoke"]
        for cut in [False, True]:
            cost, steps = path(
                edges, "S1-R1", f"S{spoke}-R1", "Tunnel" + str(link["id"]) if cut else None
            )
            expected = (110 if doc.edge_pair else 100 if doc.backup else None) if cut else 10
            add(
                f"S1 → S{spoke}",
                "Primary withdrawn" if cut else "Normal WAN",
                cost == expected if expected is not None else None,
                (" → ".join(steps) + f" · cost {cost}") if steps else "No alternate route",
            )
    counts = Counter(row["status"] for row in rows)
    return dict(
        design=field.template(doc.model_dump(mode="json"), plan)["design"],
        mode="Calculated model only",
        checks=rows,
        counts=dict(counts),
        lab_branches=[s["index"] for s in plan["sites"][1:] if doc.edge_pair and doc.ipv6],
    )
