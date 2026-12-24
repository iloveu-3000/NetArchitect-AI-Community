"""Calculate address demand and select a subnet for an ordinary IPv4 LAN."""

import math
from fractions import Fraction
from ipaddress import IPv4Network


def calculate_demand(
    current_devices: int,
    growth_percent: int | float,
    gateway_count: int,
    other_reserved_hosts: int = 0,
) -> dict[str, int]:
    """Apply growth to the endpoints once, then add infrastructure addresses."""
    if type(current_devices) is not int or current_devices < 1:
        raise ValueError("current_devices must be a positive whole number.")
    if type(growth_percent) not in (int, float) or growth_percent < 0:
        raise ValueError("growth_percent must be a number of 0 or more.")
    if isinstance(growth_percent, float) and not math.isfinite(growth_percent):
        raise ValueError("growth_percent must be finite.")
    for name, count in (
        ("gateway_count", gateway_count),
        ("other_reserved_hosts", other_reserved_hosts),
    ):
        if type(count) is not int or count < 0:
            raise ValueError(f"{name} must be a whole number of 0 or more.")

    # Keep decimal percentages exact so rounding up never adds a phantom device.
    rate = Fraction(str(growth_percent)) / 100
    extra_devices = math.ceil(current_devices * rate)
    planned_devices = current_devices + extra_devices
    required_ips = planned_devices + gateway_count + other_reserved_hosts

    return {
        "extra_devices": extra_devices,
        "planned_devices": planned_devices,
        "required_ips": required_ips,
    }


def choose_prefix(required_ips: int) -> int:
    """Find the smallest LAN with enough usable addresses, starting at /30."""
    if type(required_ips) is not int or required_ips < 1:
        raise ValueError("required_ips must be a positive whole number.")

    for prefix in range(30, -1, -1):
        host_bits = 32 - prefix
        usable = 2**host_bits - 2
        if usable >= required_ips:
            return prefix

    raise ValueError("The requested number of addresses exceeds IPv4 capacity.")


def _read_block(value: str, field: str) -> IPv4Network:
    """Reject malformed or misaligned blocks instead of changing their boundaries."""
    if not isinstance(value, str) or "/" not in value or not value.split("/", 1)[1].isdigit():
        raise ValueError(f"{field} must be an IPv4 CIDR block such as 10.0.40.0/24.")
    try:
        return IPv4Network(value)
    except ValueError as error:
        raise ValueError(f"Invalid {field}: {error}") from error


def _first_free_block(parent: IPv4Network, prefix: int, occupied: list[IPv4Network]) -> IPv4Network:
    """Start at the lowest address and jump past conflicts without listing every host."""
    candidate = IPv4Network((parent.network_address, prefix))
    for used in sorted(occupied):
        if not candidate.overlaps(used):
            continue

        # Overlapping CIDR blocks are nested. Skip the larger block so the
        # next candidate starts on a valid boundary even for a single used IP.
        end = max(candidate.broadcast_address, used.broadcast_address)
        if end >= parent.broadcast_address:
            raise ValueError(
                f"No free /{prefix} inside {parent}. Occupied block {used} "
                "overlaps the last available candidate."
            )
        candidate = IPv4Network((end + 1, prefix))

    return candidate


def calculate_subnet(
    required_ips: int,
    available_block: str,
    existing_subnets: list[str] | tuple[str, ...] = (),
) -> dict[str, str | int]:
    """Choose the lowest free, correctly sized subnet within the supplied IPv4 block."""
    prefix = choose_prefix(required_ips)
    parent = _read_block(available_block, "available_block")
    if parent.prefixlen > 30:
        raise ValueError("For an office LAN, available_block must be /30 or larger in size.")
    if prefix < parent.prefixlen:
        capacity = parent.num_addresses - 2
        raise ValueError(
            f"{parent} has {capacity} usable addresses. Need {required_ips}, "
            f"short by {required_ips - capacity}. Minimum subnet size: /{prefix}."
        )

    if not isinstance(existing_subnets, (list, tuple)):
        raise ValueError("lab_baseline.existing_subnets must be a list of IPv4 CIDR blocks.")
    occupied = [
        _read_block(value, f"existing_subnets[{index}]") for index, value in enumerate(existing_subnets)
    ]
    subnet = _first_free_block(parent, prefix, occupied)
    usable = subnet.num_addresses - 2
    return {
        "subnet": str(subnet),
        "prefix": subnet.prefixlen,
        "network_address": str(subnet.network_address),
        "subnet_mask": str(subnet.netmask),
        "first_usable": str(subnet.network_address + 1),
        "last_usable": str(subnet.broadcast_address - 1),
        "broadcast_address": str(subnet.broadcast_address),
        "total_addresses": subnet.num_addresses,
        "usable_addresses": usable,
        "spare_addresses": usable - required_ips,
    }
