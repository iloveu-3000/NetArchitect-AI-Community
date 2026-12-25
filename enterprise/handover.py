"""Generate portable review documents from exactly one calculated revision."""

from html import escape
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from designer.export import csv_bytes, package
from enterprise import reports
from enterprise.delivery import engineering


def handover(item):
    plan, doc = item["output"], item["payload"]
    data = BytesIO(package(item))
    ref = f"P{item['project_id']} R{item['number']} · {item['status']}"
    scope = f"{doc['customer']} · {doc['name']} · {ref}"
    summary = plan["summary"]
    hld = [
        scope,
        plan["architecture"],
        plan["vpn"],
        f"{summary['devices']} endpoints today and {summary['forecast']} projected. Address space {doc['block']}.",
        *[s["name"] + " · " + s["block"] + " · " + s["architecture"] for s in plan["sites"]],
        *[
            f"S1 to S{e['spoke']} · {e['path']} · Tunnel{e['id']} · {e['cidr']} · cost {e['cost']}"
            for e in plan["links"]
        ],
        *plan["errors"],
        *plan["warnings"],
    ]
    dns = ", ".join(doc.get("dns") or []) or "not set"
    lld = [
        scope,
        "Generic reference only. VPN and WAN require separate provisioning.",
        "DNS servers · " + dns,
        "DHCP · "
        + (
            "Relay to " + ", ".join(doc["dhcp_servers"])
            if doc.get("dhcp_servers")
            else "Local pools on R1"
        ),
    ]
    bom = [
        scope,
        f"SGD {summary['cost']:,.2f} · "
        + (f"{doc['quote']} {doc['quoted_on']}" if doc["quote"] else "Example prices"),
    ]
    mop = [
        scope,
        "1. Confirm maintenance window, approval, responsibilities and out-of-band access.",
        "2. Record running state and back up each device. Check restoration in an authorized lab.",
        "3. Compare the port map, VLAN list and gateway addresses against the site records.",
        "4. Rehearse the LAN changes in isolation. Validate trunks before enabling access ports.",
        "5. Complete VPN peer, identity and WAN settings separately. Confirm the routing neighbors.",
        "6. Stop on management loss, incorrect leases, policy violations or missing routes.",
        "7. Restore validated backups in reverse order. Compare with the recorded baseline and log evidence.",
        "8. Obtain acceptance and file the service owner’s sign-off. This package does not authorize deployment.",
    ]
    tests = [["Site", "Check", "Expected", "Actual", "Result", "Witness"]]
    policy = [["Site", "Source", "Destination", "Service", "Requested action"]]
    placement = [["Site", "AP", "X metres", "Y metres", "Floor length", "Floor width"]]
    for s, office in zip(plan["sites"], doc["sites"]):
        name, hw = s["name"], s["hardware"]
        lld += [
            f"{name} · S{s['index']} · {s['block']} · {office['mbps']} Mbps",
            f"{hw['ports']} forecast ports · {hw['required']} W required with reserve",
        ]
        if s.get("traffic", {}).get("per_ap"):
            t = s["traffic"]
            lld.append(
                f"Wireless load · {t['active']} clients · {t['peak']} Mbps aggregate · {t['per_ap']} Mbps per AP · {t['needed']} AP minimum from traffic."
            )
        if s.get("paired"):
            lld.append(
                "Use interconnects.csv for both routed edge trunks."
                if hw.get("backbone")
                else f"R2 Gi0/0 to SW{hw['count']} second uplink. R1 is preferred."
            )
            if s.get("transit"):
                lld.append(f"R1 and R2 Gi0/1 crosslink · {s['transit']} · primary on R1, backup on R2.")
            tests.append(
                [
                    name,
                    "HSRPv2 and upstream loss",
                    "Test gateway takeover, routing and new lease availability independently",
                    "",
                    "Pending",
                    "",
                ]
            )
        if s.get("ipv6"):
            lld.append(f"IPv6 reservation {s['ipv6']} · see ipv6.csv · no activation")
            tests.append(
                [
                    name,
                    "IPv6 policy",
                    "Verify RA, DNS, ICMPv6, routing and guest isolation before use",
                    "",
                    "Pending",
                    "",
                ]
            )
        for r in s["allocations"]:
            if r.get("edges"):
                lld.append(f"VLAN {r['vlan']} · R1 {r['edges'][0]} · R2 {r['edges'][1]}")
            if v := r.get("v6"):
                lld.append(f"VLAN {r['vlan']} · {v['prefix']} · {v['use']}")
            lld.append(
                f"{r['department']} · VLAN {r['vlan']} · {r['subnet']} · gateway {r['first_usable']} · {r['zone']}"
            )
            tests.append([name, f"VLAN {r['vlan']} · gateway", r["first_usable"], "", "Pending", ""])
            if r["dhcp"]["dhcp_start"]:
                tests.append(
                    [
                        name,
                        r["department"] + " · DHCP",
                        r["dhcp"]["dhcp_start"] + " to " + r["dhcp"]["dhcp_end"],
                        "",
                        "Pending",
                        "",
                    ]
                )
                tests.append(
                    [
                        name,
                        r["department"] + " · DNS lookup",
                        "Names resolve through " + dns,
                        "",
                        "Pending",
                        "",
                    ]
                )
            if r["isolated"]:
                tests.append([name, r["department"] + " · company access", "Denied", "", "Pending", ""])
        for rule in s["policy"]:
            policy.append([name, rule["source"], rule["destination"], rule["service"], rule["action"]])
        for point in s["floor"]:
            placement.append(
                [name, point["ap"], point["x"], point["y"], office["length"], office["width"]]
            )
        if hw["aps"]:
            tests.append(
                [name, "Wi-Fi validation", "Survey and roaming targets signed off", "", "Pending", ""]
            )
        bom.extend(f"{name} · {r['qty']} × {r['item']} · SGD {r['total']:,.2f}" for r in hw["bom"])
    if plan["links"] and (doc["backup"] or doc.get("edge_pair")):
        tests.append(
            [
                "WAN",
                "Controlled path withdrawal",
                "Backup carries approved application traffic",
                "",
                "Pending",
                "",
            ]
        )
    tests.append(["All", "Customer acceptance", "Service owner sign-off", "", "Pending", ""])
    html = [
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>Network design review</title>',
        "<style>body{max-width:790px;margin:50px auto;font:16px/1.55 system-ui;color:#153c47}h1{border-top:5px solid #0a8479;padding-top:20px}section+section{break-before:page}p{break-inside:avoid}</style>",
    ]
    with ZipFile(data, "a", ZIP_DEFLATED) as z:
        if doc.get("edition") == 4:
            engineering(z, item)
            z.writestr("design-review.pdf", reports.brief(item))
            z.writestr("engineering.xlsx", reports.workbook(item))
            if doc.get("offer"):
                bom.append(
                    "Supplier " + doc["offer"]["supplier"] + " · Expires " + doc["offer"]["expires"]
                )
        for key, title, lines in [
            ("HLD", "High-level design", hld),
            ("LLD", "Low-level design", lld),
            ("BOM", "Bill of materials", bom),
            ("MOP", "Method of procedure", mop),
        ]:
            z.writestr(key + ".md", "# " + title + "\n\n" + "\n\n".join(lines) + "\n")
            html.append(
                "<section><h1>"
                + title
                + "</h1>"
                + "".join("<p>" + escape(line) + "</p>" for line in lines)
                + "</section>"
            )
        z.writestr("review.html", "".join(html) + "</html>")
        for key, rows in [("UAT", tests), ("floor", placement), ("firewall-intent", policy)]:
            z.writestr(key + ".csv", csv_bytes(rows))
    return data.getvalue()
