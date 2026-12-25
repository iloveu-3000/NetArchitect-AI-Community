"""Physical LAN schedule. Graph reachability assumes successful protocol convergence."""

from collections import Counter
from ipaddress import IPv4Address, IPv4Network

from designer.export import csv_bytes
from enterprise.catalogue import INVENTORY, price


def adjacency(graph, removed="", cut=""):
    neighbors = {k: [] for k in graph["nodes"] if k != removed}
    for link in graph["links"]:
        a, b = link["a"], link["b"]
        if link["id"] != cut and a in neighbors and b in neighbors:
            neighbors[a].append(b)
            neighbors[b].append(a)
    return neighbors


def split_domain(graph, removed="", cut=""):
    edges = adjacency(graph, removed, cut)
    access = [k for k in edges if k.startswith("SW")]
    if not access:
        return False
    queue = [access[0]]
    reached = set(queue)
    for current in queue:
        for other in edges[current]:
            if other not in reached and not other.startswith("R"):
                reached.add(other)
                queue.append(other)
    return not set(access).issubset(reached)


def paths(graph, removed="", cut=""):
    neighbors = adjacency(graph, removed, cut)
    found = {}
    for start in neighbors:
        if not start.startswith("SW"):
            continue
        queue = [[start]]
        seen = {start}
        found[start] = []
        for path in queue:
            if path[-1].startswith("R"):
                found[start] = path
                break
            for peer in sorted(neighbors[path[-1]]):
                if peer not in seen:
                    seen.add(peer)
                    queue.append([*path, peer])
    return found


def scenarios(graph):
    cases = []

    def record(kind, key, remaining):
        lost = [node for node, path in remaining.items() if not path]
        if kind == "Device" and key.startswith("SW"):
            lost.append(key)
        split = split_domain(graph, key if kind == "Device" else "", key if kind == "Link" else "")
        cases.append(dict(kind=kind, key=key, unreachable=lost, paths=remaining, split=split))

    record("Normal", "Baseline", paths(graph))
    for e in graph["links"]:
        record("Link", e["id"], paths(graph, cut=e["id"]))
    for node in graph["nodes"]:
        record("Device", node, paths(graph, removed=node))
    return cases


def build(site, office, doc, plan):
    p, f = doc.equipment, office.fabric
    hw = site["hardware"]
    paired = site["paired"]
    count = hw["count"]
    graph = dict(mode=f.mode, nodes={}, links=[])
    site["fabric"] = graph
    nodes = graph["nodes"]
    ports = Counter()
    for k in range(1, 3 if paired else 2):
        nodes[f"R{k}"] = dict(role="Edge", model=hw["bom"][0]["item"], limit=1)
    for node in f.nodes():
        core = node.startswith("C")
        model = p.core if core else p.distribution
        nodes[node] = dict(
            role="Core" if core else "Distribution", model=model, limit=INVENTORY[model]["ports"]
        )
    for k in range(1, count + 1):
        nodes[f"SW{k}"] = dict(role="Access", model=hw["model"], limit=4)

    def wire(a, b, speed=1, bundle=""):
        def port(node):
            ports[node] += 1
            idx = ports[node]
            if node.startswith("R"):
                return "Gi0/0"
            if node.startswith("SW"):
                return f"ge-0/2/{idx - 1}" if doc.vendor == "Juniper" else f"Gi1/1/{idx}"
            return f"Port {idx}"

        links = graph["links"]
        media = (
            "1G handoff"
            if a.startswith("R")
            else "1G trunk"
            if speed == 1
            else ("10GBASE-SR" if f.medium == "OM3" else "10GBASE-LR")
        )
        links.append(
            dict(
                id=f"L{len(links) + 1}",
                a=a,
                b=b,
                left=port(a),
                right=port(b),
                gbps=speed,
                bundle=bundle,
                media=media,
            )
        )

    if not f.nodes():
        wire("R1", "SW1")
        for i in range(1, count):
            wire(f"SW{i}", f"SW{i + 1}")
        if paired:
            wire("R2", f"SW{count}")
    else:
        for i in (1, 2):
            wire(f"R{i}", f"C{i}")
            wire("C1", "C2", 10, "Po1")
        if f.mode == "campus":
            for i in (1, 2):
                wire("D1", "D2", 10, "Po2")
                for j in (1, 2):
                    wire(f"C{i}", f"D{j}", 10)
        upper = "D" if f.mode == "campus" else "C"
        for i in range(1, count + 1):
            for j in (1, 2):
                wire(f"SW{i}", upper + str(j))
        ten = sum(e["gbps"] == 10 for e in graph["links"])
        reach = 300 if f.medium == "OM3" else 10000
        if f.longest_m > reach:
            plan["errors"].append(
                f"{site['name']} · {f.medium} run {f.longest_m} m exceeds the modeled {reach} m 10G limit."
            )
        price(
            hw, ("10GBASE-SR" if f.medium == "OM3" else "10GBASE-LR") + " optics", 2 * ten, p.optic_price
        )
        graph["optic_count"] = 2 * ten
        graph["medium"] = f.medium
        graph["longest_m"] = f.longest_m
        notes = [
            "Switching intent only. Map logical ports to approved interfaces before staging.",
            "VLAN trunks · " + ", ".join(str(r["vlan"]) for r in site["allocations"]),
            "Use a common interoperable spanning-tree mode. Set C1 as primary root, C2 as secondary.",
            "Use active LACP on same-pair Po1 and Po2 members where listed. Never aggregate across independent chassis.",
            "Keep access uplinks independent and test spanning-tree convergence, native VLANs and loop protection.",
        ]
        for e in graph["links"]:
            notes.append(
                f"{e['id']}  {e['a']} {e['left']} ↔ {e['b']} {e['right']} · {e['media']} · {e['bundle'] or 'independent'}"
            )
        site["configs"][f"S{site['index']}-switching-intent.txt"] = "\n".join(notes) + "\n"
        plan["warnings"].append(
            f"{site['name']} · Confirm module support, 1G handoffs, 10G optical budget, licensing and spanning tree. Switch rack units are aggregated. Price 1G handoffs separately."
        )
    for k, node in nodes.items():
        node["ports"] = ports[k]
    graph["cases"] = scenarios(graph)
    if any(c["split"] for c in graph["cases"]):
        plan["warnings"].append(
            f"{site['name']} · A single failure can partition a VLAN. Test first-hop redundancy and compare independent uplinks."
        )
    hw["total"] = round(sum(r["total"] for r in hw["bom"]), 2)


def audit(site):
    graph = site["fabric"]
    if graph["mode"] == "branch":
        return []
    rows = site["allocations"]
    subnet = IPv4Network(next(a["subnet"] for a in rows if a["infra"]))
    ips = [IPv4Address(m["ip"]) for m in site["hardware"]["management"]]
    ports = [
        (e[node], e[label]) for e in graph["links"] for node, label in (("a", "left"), ("b", "right"))
    ]
    valid = len(set(ports)) == len(ports) and all(
        0 < n["ports"] <= n["limit"] for n in graph["nodes"].values()
    )
    valid &= len(ips) == len(set(ips)) and all(subnet[3] < ip <= subnet[-2] for ip in ips)
    cases = scenarios(graph)
    required = [c for c in cases if not c["key"].startswith("SW")]
    return [
        dict(
            scope=site["name"],
            name="Backbone ports and management addresses",
            passed=valid,
            detail=f"{len(ports)} link ends and {len(ips)} managed assets",
        ),
        dict(
            scope=site["name"],
            name="Single link, edge and upstream switch loss",
            passed=all(not c["unreachable"] and not c["split"] for c in required),
            detail=f"{len(required) - 1} physical alternatives checked. Assumes convergence. Local access switch failure disconnects its clients.",
        ),
    ]


def export(archive, plan):
    ports = [["Site", "Link", "From", "Port", "To", "Port", "Gbps", "Media", "LACP"]]
    failures = [
        [
            "Site",
            "Failure",
            "Component",
            "Unreachable access switches",
            "Split LAN",
            "Surviving candidate paths",
        ]
    ]
    inventory = [["Site", "Device", "Role", "Model", "Used ports", "Modeled ports"]]
    for site in plan["sites"]:
        graph = site.get("fabric")
        if not graph:
            continue
        label = site["name"]
        for key, device in graph["nodes"].items():
            inventory.append(
                [label, key, device["role"], device["model"], device["ports"], device["limit"]]
            )
        for link in graph["links"]:
            ports.append(
                [label, *[link[k] for k in ("id", "a", "left", "b", "right", "gbps", "media", "bundle")]]
            )
        for case in graph["cases"]:
            failures.append(
                [
                    label,
                    case["kind"],
                    case["key"],
                    " ".join(case["unreachable"]) or "None",
                    "Yes" if case.get("split") else "No",
                    " / ".join(" → ".join(path) for path in case["paths"].values() if path),
                ]
            )
    if len(ports) > 1:
        for name, rows in (
            ("interconnects", ports),
            ("failure-analysis", failures),
            ("switching-inventory", inventory),
        ):
            archive.writestr(name + ".csv", csv_bytes(rows))
