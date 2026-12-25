"""Separate outward-facing proposal and internal engineering deliverables."""

import json
from html import escape
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from designer.export import csv_bytes
from enterprise import fabric, field, procurement, simulators


def proposal(item):
    doc, plan = item["payload"], item["output"]
    stats = plan["summary"]
    from datetime import date

    price = doc.get("offer")
    show_prices = bool(
        price
        and not any(s["hardware"].get("backbone") for s in plan["sites"])
        and not doc.get("equipment", {}).get("firewall")
        and date.fromisoformat(price["expires"]) >= date.today()
        and not plan["errors"]
    )
    label = (
        "Supplier quote through " + price["expires"]
        if price
        else "Manual price inputs"
        if doc.get("quote")
        else "Illustrative prices"
    )
    html = [
        """<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Network design proposal</title><style>
    body{max-width:780px;margin:5vh auto;padding:0 5%;color:#153840;font:16px/1.6 system-ui}
    header{border-top:6px solid #007967;padding-top:18px}small{color:#006456;font-weight:700;letter-spacing:1px}
    h1{line-height:1.2;margin:14px 0}h2{margin-bottom:0}strong{font-size:24px}section{break-inside:avoid}
    table{width:100%;border-collapse:collapse;font-size:14px}td,th{padding:8px;text-align:right;border-bottom:1px solid #cfdfde}
    td:first-child,th:first-child{text-align:left}p{color:#486064}body{overflow-wrap:anywhere}
    </style><header><small>NETARCHITECT AI &nbsp; / &nbsp; PROPOSAL FOR REVIEW</small>""",
        f"<h1>{escape(doc['name'])}</h1>{escape(doc['customer'])} · Revision {item['number'] or 'draft'}</header>",
        f"<p>{stats['sites']} sites · {stats['devices']} endpoints today · {stats['forecast']} projected</p>",
        (
            f"<strong>SGD {stats['cost']:,.2f}</strong> equipment subtotal · {escape(label)}"
            if show_prices
            else "<strong>Quantities only</strong> · Confirm supplier prices before purchase."
        ),
        "<p>Excludes taxes, licences, optics, cabling, racks, circuits, unlisted hardware, support and installation. "
        "Confirm product availability, a site survey and final pricing before purchase.</p>",
    ]
    if plan["errors"]:
        html.append("<p><b>Hold for redesign. Outstanding planning checks prevent approval.</b></p>")
    for site in plan["sites"]:
        hw, rf = site["hardware"], site.get("rf")
        html.append(
            f"<section><h2>{escape(site['name'])}</h2><p>{hw['ports']} planned ports · {hw['aps']} access points"
            + (f" · {rf['coverage']}% of simulated points reach {rf['target']} dBm" if rf else "")
            + "</p>"
        )
        html.append(
            "<table><tr><th>Equipment</th><th>Units</th>"
            + ("<th>Unit SGD</th><th>Subtotal SGD</th>" if show_prices else "")
            + "</tr>"
        )
        for part in hw["bom"]:
            prices = f"<td>{part['unit']:,.2f}</td><td>{part['total']:,.2f}</td>" if show_prices else ""
            html.append(f"<tr><td>{escape(part['item'])}</td><td>{part['qty']}</td>{prices}</tr>")
        html.append("</table></section>")
    html.append(
        "<p>Scope is preliminary. Coverage is an estimate. This document grants no purchasing or deployment approval.</p></html>"
    )
    return "".join(html)


def customer_file(item):
    out = BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as archive:
        archive.writestr("proposal.html", proposal(item))
    return out.getvalue()


def engineering(archive, item):
    archive.writestr("proposal.html", proposal(item))
    cables = [
        [
            "Site",
            "Run",
            "Switch and logical port",
            "Panel",
            "Group",
            "Destination",
            "Use",
            "Estimated metres",
        ]
    ]
    rack = [["Site", "Unit from base", "Assignment", "Available U"]]
    review = [["Scope", "Check", "Status", "Evidence"]]
    plan = item["output"]
    fabric.export(archive, plan)
    if plan.get("simulation"):
        archive.writestr("virtual-validation.json", json.dumps(plan["simulation"], indent=2))
    archive.writestr("supplier-request.csv", procurement.template(plan))
    if all("paired" in site for site in plan["sites"]):
        archive.writestr(
            "field-evidence.json", json.dumps(field.template(item["payload"], plan), indent=2)
        )
    families = [["Site or link", "VLAN or tunnel", "IPv6 prefix", "R1 or hub", "R2 or branch", "Purpose"]]
    failover = [["Site", "VLAN", "Virtual gateway", "R1", "R2", "Routed crosslink"]]
    channels = [
        [
            "Site",
            "AP",
            "Band GHz",
            "Channel",
            "Width MHz",
            "Noise dBm",
            "SINR target dB",
            "Joint coverage %",
            "Dual AP coverage %",
        ]
    ]
    for s in plan["sites"]:
        if v := s.get("cross6"):
            families.append([s["name"], "Gi0/1", v["prefix"], v["r1"], v["r2"], "Routed crosslink"])
        if (rf := s.get("rf")) and "channels" in rf:
            for n, ch in enumerate(rf["channels"], 1):
                channels.append(
                    [
                        s["name"],
                        n,
                        rf["band"],
                        ch,
                        20,
                        rf["noise"],
                        rf["min_sinr"],
                        rf["usable"],
                        rf["overlap"],
                    ]
                )
        for a in s["allocations"]:
            if a.get("edges"):
                failover.append(
                    [s["name"], a["vlan"], a["first_usable"], *a["edges"], s.get("transit", "")]
                )
            if v := a.get("v6"):
                families.append([s["name"], a["vlan"], v["prefix"], v["r1"], v["r2"], v["use"]])
    for e in plan["links"]:
        if v := e.get("v6"):
            families.append([e["path"], e["id"], v["prefix"], v["r1"], v["r2"], v["use"]])
    for name, table in [("ipv6", families), ("gateways", failover), ("channels", channels)]:
        if len(table) > 1:
            archive.writestr(name + ".csv", csv_bytes(table))
    for c in plan["audit"]:
        review.append([c["scope"], c["name"], "PASS" if c["passed"] else "BLOCK", c["detail"]])
    for k, status in (("errors", "BLOCK"), ("warnings", "REVIEW")):
        review.extend(["Project", "Planning notes", status, msg] for msg in plan[k])
    archive.writestr("design-checks.csv", csv_bytes(review))
    static = [
        [
            "Site",
            "Department",
            "VLAN",
            "Gateway",
            "Fixed printers from",
            "Through",
            "DHCP clients",
            "Lease capacity",
        ]
    ]
    for site in plan["sites"]:
        for a in site["allocations"]:
            d = a["dhcp"]
            static.append(
                [
                    site["name"],
                    a["department"],
                    a["vlan"],
                    a["first_usable"],
                    *(d["fixed_printers"] or ("", "")),
                    d["dynamic_clients"],
                    d["lease_capacity"],
                ]
            )
    archive.writestr("reservations.csv", csv_bytes(static))
    samples = [
        [
            "Site",
            "X metres",
            "Y metres",
            "Best dBm",
            "Goal dBm",
            "GHz",
            "EIRP dBm",
            "Exponent",
            "Co-channel SINR dB",
        ]
    ]
    for site, office in zip(item["output"]["sites"], item["payload"]["sites"]):
        name = site["name"]
        for i, unit in enumerate(site["rack"]["items"], 1):
            rack.append([name, i, unit, site["rack"]["units"]])
        for run in site["rack"]["cables"]:
            cables.append(
                [
                    name,
                    run["id"],
                    run["switch"],
                    run["panel"],
                    run["group"],
                    run["destination"],
                    "Reserved" if run["future"] else "Current",
                    run["metres"] if run["metres"] is not None else "Measure",
                ]
            )
        if rf := site.get("rf"):
            for j, row in enumerate(rf["cells"]):
                for i, power in enumerate(row):
                    samples.append(
                        [
                            name,
                            round((i + 0.5) * office["length"] / len(row), 3),
                            round((j + 0.5) * office["width"] / len(rf["cells"]), 3),
                            power,
                            rf["target"],
                            rf["band"],
                            rf["eirp"],
                            rf["exponent"],
                            rf["sinr"][j][i] if "sinr" in rf else "",
                        ]
                    )
        simulators.export(archive, site)
    for key, rows in [("cables", cables), ("rack", rack), ("rf-samples", samples)]:
        archive.writestr(key + ".csv", csv_bytes(rows))
