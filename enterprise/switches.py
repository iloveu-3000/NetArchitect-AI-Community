"""Generate Junos ELS access switch review drafts from validated numeric fields only."""


def junos(site):
    hw, rows, idx = site["hardware"], site["allocations"], site["index"]
    mgmt = next(a for a in rows if a["infra"])
    tags = " ".join("LAN_" + str(a["vlan"]) for a in rows)
    wifi = " ".join("LAN_" + str(a["vlan"]) for a in rows if a["infra"] or a["wifi"])
    verified = True
    for box in hw["boxes"]:
        name = f"S{idx}-SW{box['id']}"
        vid = mgmt["vlan"]
        ip = hw["management"][box["id"] - 1]["ip"]
        lines = [f"set system host-name {name}"]
        for row in rows:
            tag = row["vlan"]
            lines.append(f"set vlans LAN_{tag} vlan-id {tag}")
        lines.extend(
            [
                f"set vlans LAN_{vid} l3-interface irb.{vid}",
                f"set interfaces irb unit {vid} family inet address {ip}/{mgmt['prefix']}",
                f"set routing-options static route 0.0.0.0/0 next-hop {mgmt['first_usable']}",
            ]
        )

        def configure(port, mode, members):
            path = f"set interfaces {port} unit 0 family ethernet-switching"
            lines.extend([f"{path} interface-mode {mode}", f"{path} vlan members [ {members} ]"])

        for n in range(2 if box["id"] < hw["count"] or site.get("paired") else 1):
            configure(f"ge-0/2/{n}", "trunk", tags)
        for n in range(hw["width"]):
            port = f"ge-0/0/{n}"
            if n >= len(box["ports"]):
                lines.append(f"set interfaces {port} disable")
                continue
            entry = box["ports"][n]
            if entry["kind"] == "ap":
                lines.append(f"set interfaces {port} native-vlan-id {vid}")
                configure(port, "trunk", wifi)
            else:
                configure(port, "access", f"LAN_{entry['vlan']}")
            if entry["future"]:
                lines.append(f"set interfaces {port} disable")
            elif entry["watts"]:
                lines.append(f"set poe interface {port}")
        text = "\n".join(lines) + "\n"
        site["configs"][name + ".set"] = text
        for p in box["ports"]:
            path = "set interfaces ge-0/0/" + str(p["port"] - 1)
            verified &= (path + " disable\n" in text) == p["future"]
            verified &= (
                path
                + " unit 0 family ethernet-switching vlan members [ "
                + (wifi if p["kind"] == "ap" else f"LAN_{p['vlan']}")
                + " ]\n"
            ) in text
        verified &= all(f"set vlans LAN_{a['vlan']} vlan-id {a['vlan']}\n" in text for a in rows)
        verified &= all(
            f"ge-0/2/{i} unit 0 family ethernet-switching vlan members [ {tags} ]" in text
            for i in range(2 if box["id"] < hw["count"] or site.get("paired") else 1)
        )
    site["checks"]["Junos access and trunk mapping"] = verified
    return verified
