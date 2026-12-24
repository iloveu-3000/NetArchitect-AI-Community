"""Plan one IPv4 LAN or several LANs sharing an address block."""

import argparse
from pathlib import Path

from planner.addressing import calculate_demand, calculate_subnet
from planner.checks import review_project
from planner.lan import plan_lan
from planner.report import dhcp_lines, validation_report, vlan_lines
from planner.request import read_project
from planner.vlsm import plan_vlsm

SALES_FILE = Path(__file__).resolve().parent / "examples" / "sales-request.json"


def planning_report(total, project, growth_override=None, block_override=None):
    """Keep earlier inventory and growth reports usable when no block was supplied."""
    assumptions = project.get("proposed_assumptions")
    if assumptions is None:
        if growth_override is not None or block_override is not None:
            raise ValueError("Add proposed_assumptions with growth_percent and gateway_count.")
        return "Inventory only. Add proposed_assumptions to calculate address demand."

    growth = assumptions.get("growth_percent")
    if growth_override is not None:
        growth = growth_override
    gateways = assumptions.get("gateway_count")
    reserved = assumptions.get("other_reserved_hosts", 0)
    result = calculate_demand(total, growth, gateways, reserved)

    report = (
        f"Growth allowance: {str(growth).removesuffix('.0')}%\n"
        f"Extra devices: {result['extra_devices']}\n"
        f"Devices after growth: {result['planned_devices']}\n"
        f"Gateway addresses: {gateways}\n"
        f"Other reserved addresses: {reserved}\n"
        f"Usable IP addresses required: {result['required_ips']}"
    )

    if block_override is None and "available_block" not in assumptions:
        return report + "\nSupply --available-block to select a subnet."
    block = block_override if block_override is not None else assumptions["available_block"]
    baseline = project.get("lab_baseline", {})
    if not isinstance(baseline, dict):
        raise ValueError("lab_baseline must be a JSON object.")
    existing = baseline.get("existing_subnets", [])
    plan = calculate_subnet(result["required_ips"], block, existing)
    inventory = (
        f"Checked against {len(existing)} recorded allocations."
        if existing
        else "No recorded allocations supplied. Verify availability before use."
    )
    return (
        f"{report}\n\n"
        f"Available block: {block}\n"
        f"Recommended subnet: {plan['subnet']}\n"
        f"Subnet mask: {plan['subnet_mask']}\n"
        f"Network address: {plan['network_address']}\n"
        f"Usable range: {plan['first_usable']} - {plan['last_usable']}\n"
        f"Broadcast address: {plan['broadcast_address']}\n"
        f"Total addresses: {plan['total_addresses']}\n"
        f"Usable addresses: {plan['usable_addresses']}\n"
        f"Spare after growth: {plan['spare_addresses']}\n"
        f"{inventory}"
    )


def vlsm_report(result):
    """Print each decision alongside the demand and the usable range."""
    title = "VLAN and DHCP" if "vlan_inventory" in result else "VLSM"
    lines = [f"{title} proposal inside {result['available_block']}"]
    for row in result["allocations"]:
        lines.extend(
            [
                "",
                f"{row['department']} (VLAN {row['vlan']}) -> {row['subnet']}",
                f"  {row['current_devices']} devices + {row['extra_devices']} growth "
                f"+ {row['gateway_count']} gateway + {row['other_reserved_hosts']} reserved "
                f"= {row['required_ips']} required",
                f"  Mask {row['subnet_mask']} | Broadcast {row['broadcast_address']}",
                f"  {row['first_usable']} - {row['last_usable']} | "
                f"{row['usable_addresses']} usable | {row['spare_addresses']} spare",
            ]
        )
        if "dhcp" in row:
            lines.extend(dhcp_lines(row))
        for check in row["checks"]:
            lines.append(f"  {check['name']}: {check['status']}")

    lines.append("\nUnallocated CIDRs: " + (", ".join(result["unallocated"]) or "none"))
    count = result["inventory_count"]
    lines.append(
        f"Checked against {count} recorded allocations."
        if count
        else "No recorded allocations supplied. Verify availability before use."
    )
    if "vlan_inventory" in result:
        lines.extend(vlan_lines(result))
    else:
        lines.append("Proposed VLANs only. Existing VLAN availability is unverified.")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Plan IPv4 subnets, VLANs and DHCP pools.")
    parser.add_argument(
        "file",
        type=Path,
        nargs="?",
        default=SALES_FILE,
        help="Customer JSON file (default: examples/sales-request.json)",
    )
    parser.add_argument(
        "--growth-percent",
        type=float,
        help="Try a growth percentage for this run only, e.g. 25 for 25%%.",
    )
    parser.add_argument(
        "--available-block",
        metavar="CIDR",
        help="Try a different parent IPv4 block for this run, e.g. 10.0.40.0/26.",
    )
    parser.add_argument(
        "--vlan-dhcp",
        action="store_true",
        help="Plan VLANs, gateways, fixed addresses and DHCP pools for this request.",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Review a LAN design against the saved inventory. Exit 1 for blocking errors.",
    )
    args = parser.parse_args()

    try:
        project = read_project(args.file)
        if args.validate:
            review = review_project(project, args.growth_percent, args.available_block)
            print(validation_report(review))
            if review["errors"]:
                raise SystemExit(1)
            return

        if args.vlan_dhcp or "vlan_candidates" in project.get("proposed_assumptions", {}):
            result = plan_lan(project, args.growth_percent, args.available_block)
            print(vlsm_report(result))
            return

        if "departments" in project:
            result = plan_vlsm(project, args.growth_percent, args.available_block)
            print(vlsm_report(result))
            return

        request = project["request"]
        devices = request["devices"]
        total = sum(devices.values())
        report = planning_report(total, project, args.growth_percent, args.available_block)
    except (OSError, ValueError) as error:
        parser.error(f"{args.file}: {error}")

    department = request["department"]
    print(f"Department: {department}")
    for name, count in devices.items():
        print(f"  {name}: {count}")
    print(f"Total devices: {total}")
    print(report)


if __name__ == "__main__":
    main()
