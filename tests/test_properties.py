"""Independent integer oracle for growth, minimal subnets, DHCP and per-switch watts."""

from ipaddress import IPv4Address
from random import Random

from hypothesis import given, settings
from hypothesis import strategies as st

from designer.hardware import distribute
from planner.addressing import calculate_demand, choose_prefix
from planner.dhcp import plan_dhcp


def verify(devices, tenths, gateways, reserved, fixed):
    result = calculate_demand(devices, tenths / 10, gateways, reserved)
    target = (devices * (1000 + tenths) + 999) // 1000
    required = target + gateways + reserved
    assert result["planned_devices"] == target and result["required_ips"] == required
    prefix = choose_prefix(required)
    assert 32 - prefix == (required + 1).bit_length()
    pool = plan_dhcp("10.0.0.0/" + str(prefix), target, fixed, gateways, reserved)
    start = IPv4Address("10.0.0.0")
    assert pool["dynamic_clients"] == target - fixed
    assert int(IPv4Address(pool["excluded"][1])) - int(start) == fixed + gateways + reserved
    available = (1 << (32 - prefix)) - 2 - fixed - gateways - reserved
    assert pool["lease_capacity"] == available
    if available:
        assert IPv4Address(pool["dhcp_start"]) == start + fixed + gateways + reserved + 1
        assert IPv4Address(pool["dhcp_end"]) == start + (1 << (32 - prefix)) - 2
        assert pool["lease_capacity"] >= target - fixed
    else:
        assert pool["dhcp_start"] is None


def test_ten_thousand_inputs():
    rng = Random(8631)
    for i in range(10000):
        n = 1 + i
        verify(n, rng.randint(0, 3000), 1 if i % 2 else 3, i % 32, rng.randint(0, n))


@settings(max_examples=250, derandomize=True, deadline=None, database=None)
@given(
    st.integers(1, 5000),
    st.integers(0, 3000),
    st.sampled_from([1, 3]),
    st.integers(0, 1000),
    st.booleans(),
)
def test_boundary_leases(n, p, g, r, all_fixed):
    verify(n, p, g, r, n if all_fixed else 0)


@settings(max_examples=150, derandomize=True, deadline=None, database=None)
@given(
    st.lists(st.integers(0, 30), min_size=1, max_size=96), st.sampled_from([24, 48]), st.integers(0, 100)
)
def test_power_and_ports(loads, width, reserve):
    rows = [dict(department="Test", name=str(i), future=False, watts=w) for i, w in enumerate(loads)]
    boxes = distribute(rows, width, 370, reserve)
    assert boxes and len(boxes) <= 8
    assert sorted(int(p["name"]) for b in boxes for p in b["ports"]) == list(range(len(loads)))
    for b in boxes:
        assert len(b["ports"]) <= width
        assert (sum(p["watts"] for p in b["ports"]) * (100 + reserve) + 99) // 100 == b["required"] <= 370
