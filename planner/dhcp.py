"""Plan the usable addresses of one office LAN. No leases are issued."""

from ipaddress import IPv4Address, IPv4Network


def _span(start: IPv4Address, count: int) -> tuple[str, str] | None:
    """Describe a contiguous range without building a list of every address."""
    if count == 0:
        return None
    return str(start), str(start + (count - 1))


def plan_dhcp(
    subnet: str,
    planned_devices: int,
    static_printer_count: int = 0,
    gateway_count: int = 1,
    other_reserved_hosts: int = 0,
) -> dict:
    """Place fixed addresses first. Offer the remaining usable range to DHCP."""
    if not isinstance(subnet, str) or "/" not in subnet:
        raise ValueError("Expected an IPv4 subnet with a prefix length.")
    network = IPv4Network(subnet)
    if network.prefixlen > 30:
        raise ValueError("An office LAN needs a /30 or larger block.")
    for field, value in (
        ("planned_devices", planned_devices),
        ("static_printer_count", static_printer_count),
        ("gateway_count", gateway_count),
        ("other_reserved_hosts", other_reserved_hosts),
    ):
        if type(value) is not int or value < 0:
            raise ValueError(f"{field} must be a non-negative whole number.")
    if static_printer_count > planned_devices:
        raise ValueError("Fixed printers must already be included in planned_devices.")

    # A gateway is extra infrastructure. Each fixed printer is already an endpoint.
    excluded_count = gateway_count + static_printer_count + other_reserved_hosts
    dynamic_clients = planned_devices - static_printer_count
    capacity = network.num_addresses - 2 - excluded_count
    if capacity < dynamic_clients:
        raise ValueError(
            f"{network} is short by {dynamic_clients - capacity} usable addresses "
            f"for {excluded_count} exclusions and {dynamic_clients} DHCP clients."
        )

    first = network.network_address + 1
    last = network.broadcast_address - 1
    printer_start = first + gateway_count
    reserved_start = printer_start + static_printer_count
    pool_start = first + excluded_count

    return {
        "default_gateway": str(first) if gateway_count else None,
        "gateway_range": _span(first, gateway_count),
        "fixed_printers": _span(printer_start, static_printer_count),
        "other_reserved": _span(reserved_start, other_reserved_hosts),
        "excluded": _span(first, excluded_count),
        "dhcp_start": str(pool_start) if capacity else None,
        "dhcp_end": str(last) if capacity else None,
        "lease_capacity": capacity,
        "dynamic_clients": dynamic_clients,
        "spare_leases": capacity - dynamic_clients,
    }
