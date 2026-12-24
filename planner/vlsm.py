"""Plan variable-length IPv4 LANs inside a single parent block."""

from ipaddress import IPv4Network

from planner.addressing import calculate_demand, calculate_subnet, choose_prefix
from planner.request import department_requests


def size_departments(project: dict, growth_override=None) -> list[dict]:
    """Size each LAN independently, then put the largest blocks first."""
    groups = department_requests(project)
    defaults = project.get("proposed_assumptions", {})
    sized = []
    names = set()
    vlans = set()

    for group in groups:
        name = group["department"].strip()
        if name.casefold() in names:
            raise ValueError(f"Duplicate department name: {name}.")
        names.add(name.casefold())

        vlan = group.get("new_vlan") if "departments" in project else defaults.get("new_vlan")
        if type(vlan) is not int or not 1 <= vlan <= 4094:
            raise ValueError(f"{name}: new_vlan must be an integer from 1 to 4094.")
        if vlan in vlans:
            raise ValueError(f"{name}: VLAN {vlan} is already proposed for another department.")
        vlans.add(vlan)

        devices = sum(group["devices"].values())
        growth = group.get("growth_percent", defaults.get("growth_percent"))
        if growth_override is not None:
            growth = growth_override
        gateways = group.get("gateway_count", defaults.get("gateway_count"))
        reserved = group.get("other_reserved_hosts", defaults.get("other_reserved_hosts", 0))
        try:
            demand = calculate_demand(devices, growth, gateways, reserved)
            prefix = choose_prefix(demand["required_ips"])
        except ValueError as error:
            raise ValueError(f"{name}: {error}") from error

        destinations = group.get("required_destinations", [])
        if not isinstance(destinations, list) or any(
            not isinstance(item, dict)
            or not isinstance(item.get("name"), str)
            or not item["name"].strip()
            for item in destinations
        ):
            raise ValueError(f"{name}: required_destinations must list named destinations.")

        sized.append(
            {
                "department": name,
                "vlan": vlan,
                "current_devices": devices,
                "growth_percent": growth,
                "gateway_count": gateways,
                "other_reserved_hosts": reserved,
                **demand,
                "prefix": prefix,
                "checks": [{**item, "status": "Untested"} for item in destinations],
            }
        )

    # Smaller prefix number = more addresses. VLAN makes equal sizes repeatable.
    return sorted(sized, key=lambda group: (group["prefix"], group["vlan"]))


def _unallocated(block: str, occupied: list[str]) -> list[str]:
    """Subtract whole CIDRs. Ignore networks outside this parent and nested duplicates."""
    free = [IPv4Network(block)]
    for entry in occupied:
        used = IPv4Network(entry)
        remaining = []
        for space in free:
            if not space.overlaps(used):
                remaining.append(space)
            elif used.subnet_of(space):
                remaining.extend(space.address_exclude(used))
            # A space entirely covered by a larger allocation disappears.
        free = remaining
    return [str(space) for space in sorted(free)]


def plan_vlsm(project: dict, growth_override=None, block_override=None) -> dict:
    """Return a complete proposal or explain which department could not fit."""
    groups = size_departments(project, growth_override)
    block = project.get("proposed_assumptions", {}).get("available_block")
    if block_override is not None:
        block = block_override

    baseline = project.get("lab_baseline", {})
    if not isinstance(baseline, dict):
        raise ValueError("lab_baseline must be a JSON object.")
    existing = baseline.get("existing_subnets", [])
    if not isinstance(existing, (list, tuple)):
        raise ValueError("lab_baseline.existing_subnets must be a list of IPv4 CIDR blocks.")

    occupied = list(existing)
    allocations = []
    for group in groups:
        try:
            plan = calculate_subnet(group["required_ips"], block, occupied)
        except ValueError as error:
            raise ValueError(
                f"{group['department']} needs {group['required_ips']} usable IPs "
                f"(/{group['prefix']}). {error}"
            ) from error
        occupied.append(plan["subnet"])
        allocations.append({**group, **plan})

    return {
        "available_block": block,
        "allocations": allocations,
        "unallocated": _unallocated(block, occupied),
        "inventory_count": len(existing),
    }
