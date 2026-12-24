"""Review an offline LAN proposal against the request and saved lab facts."""

from ipaddress import IPv4Address, IPv4Network
from itertools import combinations

from planner.addressing import calculate_demand
from planner.lan import plan_lan
from planner.request import department_requests


def finding(severity, rule, subject, reason, impact, action):
    """Keep evidence, consequences and suggested changes separate."""
    return {
        "severity": severity,
        "rule": rule,
        "subject": subject,
        "reason": reason,
        "impact": impact,
        "action": action,
    }


def check_trunk(required, trunk):
    """Check the recorded path to R1, independently of the proposed allowed list."""
    port = trunk.get("switch_port", "Trunk to R1")
    if "allowed_vlans" not in trunk:
        return finding(
            "WARNING",
            "TRUNK_UNVERIFIED",
            port,
            "No allowed VLAN list was supplied.",
            "The path to R1 is unverified.",
            "Check the allowed lists at both ends.",
        )

    allowed = set(trunk["allowed_vlans"])
    missing = set(required) - allowed
    if not missing:
        return None

    proposed = sorted(allowed | missing)
    native = trunk.get("native_vlan")
    keep = f"Keep native VLAN {native}." if native else "Verify the native VLAN."
    return finding(
        "ERROR",
        "TRUNK_MISSING",
        port,
        f"Missing VLAN IDs {sorted(missing)}.",
        "Clients on these VLANs cannot reach R1 for DHCP over this trunk.",
        f"Review the proposed allowed list {proposed} at both ends. {keep}",
    )


def _check_port(port, vlans):
    if not port:
        return finding(
            "WARNING",
            "PORT_UNVERIFIED",
            "Test port",
            "No candidate port was supplied.",
            "The access link is unverified.",
            "Identify an available port and its VLAN.",
        )
    target = next(iter(vlans)) if len(vlans) == 1 else None
    state = "enabled" if port["enabled"] else "disabled"
    if port["enabled"] and port["vlan"] in vlans:
        return None
    desired = f"VLAN {target}" if target else "the intended department VLAN"
    return finding(
        "WARNING",
        "ACCESS_PORT",
        port.get("name", "Test port"),
        f"Candidate port is {state} in VLAN {port['vlan']}.",
        "This port cannot currently serve the proposed test client.",
        f"Choose or prepare an enabled access port in {desired}.",
    )


def _check_addresses(issues, row, net, demand, gateways, printers, reserved, needs_gateway):
    """Count the actual address intervals instead of trusting summary counters."""
    name = row["department"]
    pool = row["dhcp"]

    def error(rule, reason, impact, action):
        issues.append(finding("ERROR", rule, name, reason, impact, action))

    usable = net.num_addresses - 2
    if usable < demand["required_ips"]:
        error(
            "SUBNET_SIZE",
            f"{net} has {usable} usable IPs. Need {demand['required_ips']}.",
            "The department cannot fit.",
            "Recalculate VLSM with a larger block.",
        )

    first, last = net.network_address + 1, net.broadcast_address - 1

    def span(pair):
        if pair is None:
            return None
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError("An address range needs two endpoints.")
        start, end = map(IPv4Address, pair)
        if not first <= start <= end <= last:
            raise ValueError(f"{start} - {end} is outside {first} - {last} or reversed.")
        return start, end

    fixed = {}
    for key, count in (
        ("gateway_range", gateways),
        ("fixed_printers", printers),
        ("other_reserved", reserved),
    ):
        pair = span(pool[key])
        size = int(pair[1]) - int(pair[0]) + 1 if pair else 0
        if size != count:
            error(
                "FIXED_COUNT",
                f"{key} has {size} slots. Expected {count}.",
                "Fixed assignments disagree with the request.",
                "Rebuild the fixed ranges.",
            )
        if pair:
            fixed[key] = pair

    for (left, a), (right, b) in combinations(fixed.items(), 2):
        if a[0] <= b[1] and b[0] <= a[1]:
            error(
                "FIXED_OVERLAP",
                f"{left} overlaps {right}.",
                "Two fixed roles could share an address.",
                "Separate the fixed ranges.",
            )

    gateway = pool["default_gateway"]
    if gateway is None:
        if gateways or needs_gateway:
            error(
                "GATEWAY_MISSING",
                "No default gateway is assigned.",
                "Required remote networks may be unreachable.",
                "Plan a usable gateway IP.",
            )
    else:
        gateway = IPv4Address(gateway)
        slots = fixed.get("gateway_range")
        if not slots or not slots[0] <= gateway <= slots[1]:
            error(
                "GATEWAY_INVALID",
                f"{gateway} is outside the reserved gateway range.",
                "Clients could use an invalid next hop.",
                "Use a reserved gateway in the subnet.",
            )

    excluded = span(pool["excluded"])
    if any(not excluded or start < excluded[0] or end > excluded[1] for start, end in fixed.values()):
        error(
            "EXCLUSIONS",
            "The exclusions do not cover all fixed addresses.",
            "A reserved device could lose its address.",
            "Include every fixed range.",
        )

    start, end = pool["dhcp_start"], pool["dhcp_end"]
    dynamic = None if start is None and end is None else span((start, end))
    capacity = 0
    if dynamic:
        start, end = dynamic
        capacity = int(end) - int(start) + 1
        protected = list(fixed.values()) + ([excluded] if excluded else [])
        if any(start <= high and low <= end for low, high in protected):
            error(
                "DHCP_OVERLAP",
                f"Pool {start} - {end} includes excluded or fixed addresses.",
                "A client could receive a gateway or printer IP.",
                "Move the entire dynamic pool outside the reserved ranges.",
            )

    clients = demand["planned_devices"] - printers
    if capacity < clients:
        error(
            "DHCP_SHORT",
            f"{capacity} leases for {clients} clients. Short by {clients - capacity}.",
            "Some planned clients cannot receive a lease.",
            "Expand the pool or resize the subnet.",
        )
    elif clients and capacity == clients:
        issues.append(
            finding(
                "WARNING",
                "DHCP_FULL",
                name,
                f"{capacity} leases for {clients} planned clients.",
                "No spare leases remain after growth.",
                "Review growth before adding another client.",
            )
        )


def _review(project, plan, growth_override, block_override):
    groups = department_requests(project)
    defaults = project.get("proposed_assumptions", {})
    baseline = project.get("lab_baseline", {})
    block = defaults.get("available_block") if block_override is None else block_override
    parent = IPv4Network(block)
    requests = {group["department"].strip(): group for group in groups}
    rows = plan["allocations"]
    issues = []

    def error(rule, subject, reason, action):
        issues.append(
            finding(
                "ERROR",
                rule,
                subject,
                reason,
                "The proposed allocation cannot be used as written.",
                action,
            )
        )

    if sorted(row["department"] for row in rows) != sorted(requests):
        raise ValueError("Every requested department needs exactly one allocation.")
    if plan["available_block"] != block:
        error(
            "PARENT_CHANGED",
            "Office",
            "The plan uses a different parent block.",
            "Confirm the assigned block and rerun VLSM.",
        )

    used = [IPv4Network(value) for value in baseline.get("existing_subnets", [])]
    vlans = set()
    for row in rows:
        name = row["department"]
        group = requests[name]
        settings = group if "departments" in project else defaults
        vlan = row["vlan"]
        if type(vlan) is not int or not 1 <= vlan <= 4094:
            raise ValueError(f"{name} needs a valid VLAN ID.")
        if vlan in vlans or vlan in baseline.get("existing_vlans", []):
            error(
                "VLAN_CONFLICT",
                name,
                f"VLAN {vlan} is already assigned.",
                "Choose a free VLAN after checking the inventory.",
            )
        if vlan == baseline.get("trunk", {}).get("native_vlan"):
            error(
                "NATIVE_VLAN",
                name,
                f"VLAN {vlan} is the recorded native VLAN.",
                "Keep the native VLAN and select a separate department ID.",
            )
        if settings.get("new_vlan", vlan) != vlan:
            error(
                "VLAN_CHANGED",
                name,
                f"VLAN {vlan} differs from the requested ID.",
                "Restore the requested ID or review the change with the engineer.",
            )
        if "new_vlan" not in settings and vlan not in defaults.get("vlan_candidates", []):
            error(
                "VLAN_POLICY",
                name,
                f"VLAN {vlan} is outside the candidate list.",
                "Select an ID from the office candidate list.",
            )
        vlans.add(vlan)

        net = IPv4Network(row["subnet"])
        if net.prefixlen > 30:
            raise ValueError(f"{name} needs an ordinary LAN subnet through /30.")
        if not net.subnet_of(parent):
            error(
                "OUTSIDE_PARENT",
                name,
                f"{net} is outside {parent}.",
                "Select a block within the assigned parent.",
            )
        for other in used:
            if net.overlaps(other):
                error(
                    "SUBNET_OVERLAP",
                    name,
                    f"{net} overlaps {other}.",
                    "Rerun VLSM with all existing and proposed allocations.",
                )
        used.append(net)
        if row["subnet_mask"] != str(net.netmask):
            error(
                "MASK_MISMATCH",
                name,
                f"The subnet mask differs from {net.netmask}.",
                "Use the mask that matches the assigned prefix.",
            )

        growth = group.get("growth_percent", defaults.get("growth_percent"))
        gateways = group.get("gateway_count", defaults.get("gateway_count"))
        reserved = group.get("other_reserved_hosts", defaults.get("other_reserved_hosts", 0))
        printers = settings.get("static_printer_count", 0)
        demand = calculate_demand(
            sum(group["devices"].values()),
            growth if growth_override is None else growth_override,
            gateways,
            reserved,
        )
        targets = group.get("required_destinations", [])
        remote = any(not item.get("lab_ip") or IPv4Address(item["lab_ip"]) not in net for item in targets)
        try:
            # Keep earlier findings even when a later range cannot be parsed.
            _check_addresses(issues, row, net, demand, gateways, printers, reserved, remote)
        except (KeyError, TypeError, ValueError) as problem:
            error(
                "ADDRESS_RANGE",
                name,
                f"Invalid or missing address data. {problem}",
                f"Check the fixed and dynamic endpoints against the usable range of {net}.",
            )

    trunk = baseline.get("trunk", {})
    recorded = trunk.get("allowed_vlans")
    if recorded is not None:
        proposal = plan.get("trunk") or {}
        if not (set(recorded) | vlans).issubset(proposal.get("proposed", [])) or proposal.get(
            "native_vlan"
        ) != trunk.get("native_vlan"):
            error(
                "TRUNK_PROPOSAL",
                "Trunk",
                "The proposed list drops VLANs or changes the native VLAN.",
                "Preserve current VLANs and the native VLAN when adding new IDs.",
            )

    for item in (check_trunk(vlans, trunk), _check_port(baseline.get("candidate_lab_port"), vlans)):
        if item:
            issues.append(item)
    for key, label in (("existing_vlans", "VLAN"), ("existing_subnets", "Subnet")):
        if not baseline.get(key):
            issues.append(
                finding(
                    "WARNING",
                    label.upper() + "_UNVERIFIED",
                    label + " inventory",
                    f"Unverified. No {label} inventory was supplied.",
                    "Conflicts with existing assignments could be missed.",
                    f"Collect the current {label} inventory for this site.",
                )
            )
    return issues


def _pending_tests(project):
    """A requested destination is never evidence of a successful connection."""
    tests = []
    try:
        groups = department_requests(project)
    except ValueError:
        return tests
    for group in groups:
        destinations = group.get("required_destinations", [])
        if not isinstance(destinations, list):
            continue
        for target in destinations:
            if isinstance(target, dict) and isinstance(target.get("name"), str):
                tests.append(
                    {
                        "department": group["department"],
                        "destination": target["name"],
                        "status": "Untested",
                    }
                )
    return tests


def _summary(issues, project, rows=()):
    issues = sorted(issues, key=lambda item: item["severity"] != "ERROR")
    errors = sum(item["severity"] == "ERROR" for item in issues)
    warnings = len(issues) - errors
    if errors:
        status = "BLOCKED"
    elif warnings:
        status = "REVIEW"
    else:
        status = "PASS"
    networks = [{key: row[key] for key in ("department", "vlan", "subnet")} for row in rows]
    return {
        "status": status,
        "errors": errors,
        "warnings": warnings,
        "networks": networks,
        "findings": issues,
        "connectivity": _pending_tests(project),
    }


def validate_design(project, plan, growth_override=None, block_override=None):
    """Inspect a LAN proposal. Leave both the proposal and the evidence untouched."""
    try:
        issues = _review(project, plan, growth_override, block_override)
        return _summary(issues, project, plan["allocations"])
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        return _summary(
            [
                finding(
                    "ERROR",
                    "INVALID_DESIGN",
                    "Proposal",
                    str(error),
                    "Some checks could not run.",
                    "Correct the input fields and address ranges, then retry.",
                )
            ],
            project,
        )


def planning_failure(project, error):
    """A failed allocation has no map to validate, but still needs a review report."""
    return _summary(
        [
            finding(
                "ERROR",
                "PLANNING_FAILED",
                "Request",
                str(error),
                "No complete proposal is available for review.",
                "Resolve the reported constraint or input error and run the planner again.",
            )
        ],
        project,
    )


def review_project(project, growth_override=None, block_override=None):
    """Plan once and review. A rejected request must never produce a partial proposal."""
    try:
        plan = plan_lan(project, growth_override, block_override)
    except ValueError as error:
        return planning_failure(project, error)
    return validate_design(project, plan, growth_override, block_override)
