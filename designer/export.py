"""Downloadable design, costing, per-device drafts and review evidence."""

import csv
import json
from io import BytesIO, StringIO
from zipfile import ZIP_DEFLATED, ZipFile


def csv_bytes(rows):
    out = StringIO()
    writer = csv.writer(out)
    for fields in rows:
        writer.writerow(fields)
    return out.getvalue().encode("utf-8-sig")


def package(item):
    data = BytesIO()
    doc, plan = item["payload"], item["output"]
    version = f"P{item['project_id']} R{item['number']}"
    notes = [
        f"# {doc['name']}",
        "",
        f"{doc['customer']} · {version} · {item['status']}",
        "",
        "Engineering drafts for review. Confirm port names, platform support and inventory.",
        "Record a backup, tested rollback and approval before any real implementation.",
        f"Estimated hardware subtotal SGD {plan['summary']['cost']:,.2f}. No tax, licences, cabling or labour.",
        "",
        "## Open checks",
        *["- " + t for t in plan["errors"] + plan["warnings"]],
        "",
        "## Recommendations",
        *["- " + v["text"] for v in plan["advice"]["notes"]],
    ]
    parts = [["Site", "Profile", "Units", "SGD per unit", "SGD subtotal"]]
    ips = [["Site", "LAN", "VLAN", "Subnet", "Gateway", "DHCP start", "DHCP end", "Required", "Spare"]]
    ports = [["Site", "Switch", "Access port", "Group", "Type", "VLAN or native", "Watts", "State"]]
    with ZipFile(data, "w", ZIP_DEFLATED) as z:
        for site in plan["sites"]:
            name, n, hw = site["name"], site["index"], site["hardware"]
            notes += [
                "",
                f"## S{n} · {name} · {site['block']}",
                "",
                (
                    "See interconnects.csv for the redundant switching layout and logical port schedule."
                    if hw.get("backbone")
                    else f"S{n}-R1 Gi0/0 → SW1 ge-0/2/0. Chain ge-0/2/1 to ge-0/2/0. Subtract 1 from each access port number for Junos."
                    if doc.get("edition") == 4 and doc["vendor"] == "Juniper"
                    else f"S{n}-R1 Gi0/0 → SW1 Gi1/1/1. Chain SWn Gi1/1/2 to the next switch Gi1/1/1."
                ),
                *(
                    ["R2 Gi0/0 connects to the final switch second uplink. See gateways.csv."]
                    if site.get("paired") and not hw.get("backbone")
                    else []
                ),
                "Assign AP management untagged. Map each wireless LAN to its tagged VLAN on the AP.",
                "Use a dedicated access port for each phone. Reserved growth ports ship disabled.",
                "",
            ]
            for row in site["allocations"]:
                d = row["dhcp"]
                ips.append(
                    [
                        name,
                        row["department"],
                        row["vlan"],
                        row["subnet"],
                        row["first_usable"],
                        d["dhcp_start"],
                        d["dhcp_end"],
                        row["required_ips"],
                        row["spare_addresses"],
                    ]
                )
                notes.append(
                    f"- {row['department']} · VLAN {row['vlan']} · {row['subnet']} · gateway {row['first_usable']}"
                )
            for p in hw["bom"]:
                parts.append([name, p["item"], p["qty"], p["unit"], p["total"]])
            for box in hw["boxes"]:
                for p in box["ports"]:
                    ports.append(
                        [
                            name,
                            f"S{n}-SW{box['id']}",
                            p["port"],
                            p["name"],
                            p["kind"],
                            p["vlan"],
                            p["watts"],
                            "Reserved" if p["future"] else "Active",
                        ]
                    )
            for filename, content in site["configs"].items():
                z.writestr("drafts/" + filename, content)
        notes += [
            "",
            "## Acceptance scope",
            "Validate DHCP, inter-VLAN permissions, trunking and application traffic in an authorized lab.",
            "The automated checks examine design data. Test actual forwarding in a separate environment.",
            "No router credentials, WAN, forwarding policy beyond selected filters or production rollout are included.",
        ]
        z.writestr("handover.md", "\n".join(notes) + "\n")
        for path, rows in [("hardware", parts), ("addresses", ips), ("ports", ports)]:
            z.writestr(path + ".csv", csv_bytes(rows))
        z.writestr("project.json", json.dumps(doc, indent=2))
        z.writestr(
            "evidence.json", json.dumps({k: v for k, v in item.items() if k != "history"}, indent=2)
        )
    return data.getvalue()
