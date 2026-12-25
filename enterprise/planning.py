"""Use one deterministic calculation for the screen, package and approvals."""

from datetime import date
from ipaddress import IPv4Network
from math import ceil, sqrt

from designer.advisor import advise
from designer.planning import design, network
from designer.render import internal_dns
from enterprise import (
    __version__,
    audit,
    backbone,
    catalogue,
    fabric,
    physical,
    radio,
    supply,
    switches,
    validation,
)
from planner.vlsm import _unallocated

CATALOG = {
    "Cisco": {
        "24": "C9200L-24P-4G",
        "48": "C9200L-48P-4G",
        "source": "https://www.cisco.com/c/en/us/products/collateral/switches/catalyst-9000/nb-06-cat9k-swit-plat-faq-cte-en.pdf#page=13",
    },
    "Juniper": {
        "24": "EX3400-24P",
        "48": "EX3400-48P",
        "source": "https://www.juniper.net/gb/en/products/switches/ex-series/ex3400-ethernet-switch-datasheet.html",
    },
}


def layout(office, count):
    if not office.length:
        if office.positions:
            raise ValueError("Enter floor dimensions before placing APs.")
        return []
    if set(office.positions or {}) - {str(n + 1) for n in range(count)}:
        raise ValueError("AP count changed. Clear custom placements and recalculate.")
    points = []
    if count:
        columns = min(count, max(1, round(sqrt(count * office.length / office.width))))
        rows = ceil(count / columns)
        for k in range(count):
            r, c = divmod(k, columns)
            span = min(columns, count - r * columns)
            default = [
                round((c + 0.5) * office.length / span, 2),
                round((r + 0.5) * office.width / rows, 2),
            ]
            x, y = (office.positions or {}).get(str(k + 1), default)
            points.append(dict(ap=k + 1, x=x, y=y))
    return points


def wan(plan, project):
    # Carve point-to-point VPN interfaces only after subtracting site blocks and reservations.
    company = project.block
    used = [*project.reserved, *(s["block"] for s in plan["sites"])]
    links = []

    def allocate():
        space = next(
            (IPv4Network(v) for v in _unallocated(company, used) if IPv4Network(v).prefixlen <= 30), None
        )
        if not space:
            raise ValueError("Reserve more company space for the inter-site /30 links.")
        block = next(space.subnets(new_prefix=30))
        used.append(str(block))
        return block

    for branch in plan["sites"][1:]:
        for cost in [10, 100] if project.backup or project.edge_pair else [10]:
            block = allocate()
            links.append(
                dict(
                    id=100 + len(links),
                    hub=1,
                    spoke=branch["index"],
                    cidr=str(block),
                    left=str(block[1]),
                    right=str(block[2]),
                    cost=cost,
                    path="Primary" if cost == 10 else "Backup",
                )
            )
    plan["links"] = links
    if not links and project.backup and not project.edge_pair:
        plan["errors"].append("For a single site, remove the WAN backup option or add a second office.")
    for site in plan["sites"]:
        idx = site["index"]
        edges = [link for link in links if idx in (link["hub"], link["spoke"])]
        site["routing"] = ""
        if not edges:
            continue
        if project.edge_pair:
            site["transit"] = str(allocate())
        for role in [1, 2] if project.edge_pair else [1]:
            selected = [e for e in edges if not project.edge_pair or (e["cost"] == 10) == (role == 1)]
            interfaces = [
                (f"Tunnel{e['id']}", e["left"] if idx == 1 else e["right"], e["cost"]) for e in selected
            ]
            if project.edge_pair:
                interfaces.append(("GigabitEthernet0/1", str(IPv4Network(site["transit"])[role]), 5))
            lines = [f"! S{idx}-R{role} reference only. Requires protected tunnels and an underlay."]
            for port, ip, cost in interfaces:
                lines += [
                    f"interface {port}",
                    f" ip address {ip} 255.255.255.252",
                    f" ip ospf cost {cost}",
                    " ip ospf network point-to-point",
                    " ip ospf 10 area 0",
                    " exit",
                ]
            lines += ["router ospf 10", " passive-interface default"]
            lines += [f" no passive-interface {port}" for port, _, _ in interfaces]
            for row in site["allocations"]:
                if not (row["isolated"] or row["infra"]):
                    lines.append(
                        f" network {row['network_address']} {IPv4Network(row['subnet']).hostmask} area 0"
                    )
            text = "\n".join([*lines, " exit", "end", ""])
            site["routing"] += text
            suffix = f"-R{role}" if project.edge_pair else ""
            site["configs"][f"S{idx}{suffix}-OSPF-reference.cfg"] = text
    plan["free"] = _unallocated(company, used)


def plan_project(project):
    sized = project.model_copy(deep=True)
    catalogue.size(sized)
    for office in sized.sites:
        need = ceil(office.length * office.width / office.area_per_ap)
        if need > 100:
            raise ValueError("Split large floor areas into zones of at most 100 APs.")
        office.min_aps = max(office.min_aps, need, radio.load(office)["needed"])
        if office.min_aps > 100:
            raise ValueError(
                "Wireless traffic requires more than 100 APs. Divide this site into smaller zones."
            )
    # Every branch tunnel ends at the first site, so its router carries their combined traffic.
    hub, branches = project.sites[0], sum(s.mbps for s in project.sites[1:])
    sized.sites[0].mbps = min(1000, max(hub.mbps, branches))
    # Never put a new gateway, DHCP lease or /30 on an existing internal DNS host.
    parent = network(project.block)
    reserved = [network(r) for r in project.reserved]
    for server in [*project.dns, *project.dhcp_servers]:
        host = IPv4Network(server + "/32")
        if host.subnet_of(parent) and not any(host.subnet_of(other) for other in reserved):
            sized.reserved.append(str(host))
    sized.budget = 0
    result = design(sized)
    result["protected"] = sized.reserved
    result["warnings"] = [
        "Confirm cable runs, transceivers, availability, licences and hardware syntax.",
        "Only listed items are costed. Confirm circuits, subscriptions, services, tax and labour.",
        "Confirm actual hardware, support lifecycle, licences and feature throughput. IOS-style drafts require platform review.",
    ]
    if project.offer and date.fromisoformat(project.offer.expires) < date.today():
        result["errors"].append("The supplier quote expired. Refresh it before requesting approval.")
    if not project.quote:
        result["warnings"].append(
            "Prices are example SGD amounts. Replace them with dated supplier quotes."
        )
    result["warnings"].append(
        "Clients use DNS " + ", ".join(project.dns) + ". Confirm these servers with the customer."
        if project.dns
        else "No DNS server is set. Devices get an address but cannot open sites by name."
    )
    if branches > hub.mbps:
        result["warnings"].append(
            f"{hub.name} · Branches can send up to {branches:,} Mbps into a {hub.mbps:,} Mbps hub circuit"
            f" ({branches / hub.mbps:.1f} to 1). Raise the hub speed or record the agreed ratio."
            + (" The largest modeled router handles 1,000 Mbps." if branches > 1000 else "")
        )
    choice = supply.profile(project.vendor, project.series)
    if choice.get("module"):
        result["warnings"].append(
            "Check that the quoted switch bundle includes one C9200-NM-4G module per switch. Unbundled modules are outside the subtotal."
        )
    if project.vendor == "Juniper":
        result["warnings"].append(
            "Junos ELS switch drafts assume 1G uplinks ge-0/2/x. Confirm optics, model, PoE and syntax. The router remains IOS-style."
        )
    if len(project.sites) > 1:
        result["warnings"].append(
            "Obtain WAN underlay, VPN peer, certificate, NAT and firewall details before implementation."
        )
    if project.dhcp_servers:
        result["warnings"].append(
            "DHCP relay to "
            + ", ".join(project.dhcp_servers)
            + ". Provision synchronized external scopes with the planned ranges, gateways and DNS. Verify return routes for every VLAN, including guests. Limit helper forwarding to DHCP on the target platform."
        )
    if project.edge_pair:
        result["warnings"].append(
            "HSRPv2 protects the IPv4 gateway only. "
            + ("Test both external DHCP servers." if project.dhcp_servers else "R1 alone serves DHCP.")
            + " Test upstream tracking, independent power, switch failures and DHCP continuity. Check R2 attachment in interconnects.csv."
        )
        if len(project.sites) > 1:
            result["warnings"].append(
                "Use independent WAN paths and a dedicated routed Gi0/1 crosslink at each site. Verify OSPF convergence and underlay separation."
            )
    elif project.backup:
        result["warnings"].append(
            "Two paths still share one router at each site. Confirm independent providers and power."
        )
    if result["summary"]["aps"]:
        result["warnings"].append(
            "AP positions are a planning grid. Validate coverage, channels and interference on site."
        )
    for site, office in zip(result["sites"], sized.sites):
        hw = site["hardware"]
        hw["model"] = CATALOG[project.vendor][str(hw["width"])]
        hw["bom"][1]["item"] = hw["model"] + " · single PSU"
        supply.equip(site, project)
        if project.vendor == "Juniper":
            site["configs"] = {k: v for k, v in site["configs"].items() if "-SW" not in k}
            if not switches.junos(site):
                result["errors"].append(office.name + " · Review the Junos switch mapping.")
        catalogue.assign(site, office, project, result)
        fabric.build(site, office, project, result)
        site["floor"] = layout(office, hw["aps"])
        if hw["aps"] > 100:
            raise ValueError("Split the office into zones of up to 100 APs.")
        physical.build(site, office, result)
        site["traffic"] = radio.load(office)
        if site["traffic"]["peak"] > office.mbps:
            result["warnings"].append(
                f"{office.name} · Peak wireless demand exceeds WAN bandwidth if all traffic leaves the site. Check local traffic and concurrency."
            )
        site["capacity"] = dict(
            area=ceil(office.length * office.width / office.area_per_ap),
            density=ceil(hw["wifi"] / sized.catalog.clients_per_ap),
        )
        site["policy"] = []
        for row in site["allocations"]:
            zone = "Management" if row["infra"] else "Guest" if row["isolated"] else "Staff"
            row["zone"] = zone
            for destination, service, action in [
                ("Company", "Any", "Deny" if row["isolated"] else "Review application list"),
                ("Management", "Admin", "Deny" if not row["infra"] else "Admin allowlist required"),
                ("Internet", "Web", "Deny by default" if row["infra"] else "Request egress and NAT"),
            ]:
                site["policy"].append(
                    dict(source=row["subnet"], destination=destination, service=service, action=action)
                )
            if row["isolated"]:
                site["policy"] += [
                    dict(source=row["subnet"], destination=server, service="DNS", action="Allow")
                    for server in internal_dns(project.dns, project.block)
                ]
        site["architecture"] = (
            "Single access switch" if hw["count"] == 1 else "Chained access switches"
        ) + " and routed VLAN gateways"
        if office.fabric.nodes():
            site["architecture"] = (
                "Collapsed core" if office.fabric.mode == "collapsed" else "Three-tier campus"
            ) + " · redundant Layer 2 trunks and routed edge gateways"
        if hw["count"] > 2 and not office.fabric.nodes():
            result["warnings"].append(
                office.name
                + " · Compare a distribution pair with the proposed switch chain before approval."
            )
        if project.edge_pair:
            site["architecture"] += " · two HSRPv2 edges"
    result["summary"]["cost"] = round(sum(s["hardware"]["total"] for s in result["sites"]), 2)
    result["summary"]["switches"] = sum(
        s["hardware"]["count"] + len(s["hardware"]["backbone"]) for s in result["sites"]
    )
    if project.budget and result["summary"]["cost"] > project.budget:
        result["errors"].append(
            f"Equipment exceeds the budget by SGD {result['summary']['cost'] - project.budget:,.2f}."
        )
    if project.equipment.firewall:
        result["warnings"].append(
            "Firewall quantities cover a provisional perimeter allowance. Design routed handoffs, inspection, HA and policy separately."
        )
    if project.equipment.ap:
        result["warnings"].append(
            f"Selected AP uses a conservative {sized.catalog.ap_watts} W switch reservation per port."
        )
    wan(result, sized)
    backbone.prefixes(result, project)
    if branches > 1000:
        result["errors"].append(
            "Aggregate branch demand exceeds the 1 Gbps edge profile. Revisit the WAN design."
        )
    for site in result["sites"]:
        hw = site["hardware"]
        expected = sum(a["planned_devices"] for a in site["allocations"] if not a["infra"])
        if hw["ports"] - hw["aps"] + hw["wifi"] != expected:
            raise ValueError("Endpoint demand disagrees with access and wireless capacity.")
        for row in site["allocations"]:
            if not row["infra"] and row["dhcp"]["dynamic_clients"] and not project.dns:
                result["errors"].append(
                    site["name"] + " · Specify the DNS servers to supply through DHCP."
                )
                break
    result["architecture"] = (
        "Single office"
        if not result["links"]
        else ("Dual-path" if project.backup or project.edge_pair else "Single-path") + " hub and spoke"
    )
    if project.edge_pair:
        result["architecture"] += " · paired edge"
    result["vpn"] = (
        "Route-based IPsec intent · IKEv2 with certificate identity · provision peers separately"
        if result["links"]
        else "No inter-site tunnel"
    )
    result["planner_version"] = __version__
    result["advice"] = advise(project, result["sites"], result["summary"])
    result["audit"] = audit.inspect(result, project)
    for s in result["sites"]:
        result["audit"].extend(fabric.audit(s))
    for finding in result["audit"]:
        if not finding["passed"]:
            message = finding["scope"] + " · " + finding["name"]
            if message not in result["errors"]:
                result["errors"].append(message)
    result["simulation"] = validation.simulate(project, result)
    for row in result["simulation"]["checks"]:
        if row["status"] == "Blocked":
            result["errors"].append(row["scope"] + " · " + row["test"])
    for msg in dict.fromkeys(result["errors"]):
        if not any(not r["passed"] and r["scope"] + " · " + r["name"] == msg for r in result["audit"]):
            result["audit"].append(
                dict(scope="Project", name="Blocking finding", passed=False, detail=msg)
            )
    result["simulation"]["blockers"] = list(result["errors"])
    return result
