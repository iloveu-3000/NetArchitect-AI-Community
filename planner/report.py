"""Format the proposed network and its offline review."""


def _span(pair):
    if pair is None:
        return "none"
    start, end = pair
    return start if start == end else f"{start} - {end}"


def _ids(values):
    return ", ".join(map(str, values)) or "none"


def dhcp_lines(row):
    pool = row["dhcp"]
    addresses = f"{pool['dhcp_start']} - {pool['dhcp_end']}" if pool["lease_capacity"] else "none"
    lines = [
        f"  VLAN ID: {row['vlan_source']} | Default gateway: {pool['default_gateway'] or 'none'}",
        f"  Fixed printers: {_span(pool['fixed_printers'])}",
    ]
    if row["gateway_count"] > 1:
        lines.append(f"  Gateway addresses: {_span(pool['gateway_range'])}")
    if pool["other_reserved"]:
        lines.append(f"  Other reserved: {_span(pool['other_reserved'])}")
    lines.extend(
        [
            f"  Exclude from DHCP: {_span(pool['excluded'])}",
            f"  DHCP pool: {addresses}",
            f"  Leases: {pool['lease_capacity']} possible | "
            f"{pool['dynamic_clients']} planned | {pool['spare_leases']} spare",
        ]
    )
    return lines


def vlan_lines(result):
    lines = [f"VLAN check: {result['vlan_inventory']}."]
    trunk = result["trunk"]
    if trunk is None:
        lines.append("Trunk allowed list: Unverified.")
    else:
        native = trunk["native_vlan"]
        lines.extend(
            [
                f"{trunk['switch_port']} currently allows: {_ids(trunk['current'])}",
                f"Missing on trunk: {_ids(trunk['missing'])}",
                f"Proposed allowed list: {_ids(trunk['proposed'])}",
                f"Keep native VLAN {native}." if native else "Native VLAN: Unverified.",
            ]
        )
    port = result["candidate_lab_port"]
    if port:
        state = "enabled" if port["enabled"] else "disabled"
        lines.append(f"Review {port.get('name', 'candidate port')}: {state} in VLAN {port['vlan']}.")
    lines.append("Offline proposal only. No switch, router or DHCP server was changed.")
    return lines


def validation_report(review):
    """Display findings separately from connectivity tests that still need a lab."""
    lines = [
        f"Offline review: {review['status']}",
        f"Errors: {review['errors']} | Warnings: {review['warnings']}",
    ]
    for row in review["networks"]:
        lines.append(f"{row['department']} | VLAN {row['vlan']} | {row['subnet']}")
    for item in review["findings"]:
        lines.extend(
            [
                "",
                f"{item['severity']} [{item['rule']}] {item['subject']}",
                f"  Finding: {item['reason']}",
                f"  Impact: {item['impact']}",
                f"  Action: {item['action']}",
            ]
        )
    if review["connectivity"]:
        lines.append("")
        for check in review["connectivity"]:
            lines.append(f"{check['department']} -> {check['destination']}: {check['status']}")
    lines.append("Offline checks only. No device was contacted or changed.")
    return "\n".join(lines)
