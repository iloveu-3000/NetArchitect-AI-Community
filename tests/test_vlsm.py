"""Check a complete proposal, its boundaries and failure cases."""

import sys
from copy import deepcopy
from ipaddress import IPv4Network
from itertools import combinations
from pathlib import Path

import pytest

from main import main
from planner.request import read_project
from planner.vlsm import plan_vlsm, size_departments

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
OFFICE = EXAMPLES / "office-vlsm.json"
SALES = EXAMPLES / "sales-request.json"


@pytest.fixture
def office():
    return read_project(OFFICE)


def test_office_matches_hand_calculation(office):
    result = plan_vlsm(office)
    rows = result["allocations"]
    assert [(r["department"], r["required_ips"], r["subnet"], r["spare_addresses"]) for r in rows] == [
        ("Sales", 64, "10.0.40.0/25", 62),
        ("Finance", 55, "10.0.40.128/26", 7),
        ("HR", 25, "10.0.40.192/27", 5),
        ("IT", 13, "10.0.40.224/28", 1),
    ]
    assert rows[1]["first_usable"] == "10.0.40.129"
    assert rows[1]["last_usable"] == "10.0.40.190"
    assert rows[1]["broadcast_address"] == "10.0.40.191"
    assert result["inventory_count"] == 8
    assert result["unallocated"] == ["10.0.40.240/28"]


def test_p7_sales_and_finance_only(office):
    office["departments"] = office["departments"][1:3]
    result = plan_vlsm(office)
    assert [g["subnet"] for g in result["allocations"]] == ["10.0.40.0/25", "10.0.40.128/26"]
    assert result["unallocated"] == ["10.0.40.192/26"]
    assert result["allocations"][0] == plan_vlsm(read_project(SALES))["allocations"][0]


def test_p8_repeatable_and_untested_without_mutating_inventory(office):
    original = deepcopy(office)
    first = plan_vlsm(office)
    assert plan_vlsm(office) == first
    assert office == original
    office["departments"].reverse()
    assert plan_vlsm(office) == first
    checks = first["allocations"][0]["checks"]
    assert [(c["name"], c["status"]) for c in checks] == [
        ("Company server", "Untested"),
        ("Internet", "Untested"),
    ]


def test_vlan_breaks_ties_even_when_smaller_demand_is_first(office):
    office["departments"][0]["new_vlan"] = 55  # IT needs 15, HR needs 28. Both need /27.
    result = plan_vlsm(office, growth_override=31)
    assert [(g["department"], g["subnet"]) for g in result["allocations"][-2:]] == [
        ("IT", "10.0.40.192/27"),
        ("HR", "10.0.40.224/27"),
    ]


def test_department_specific_growth_gateways_and_reservations(office):
    office["departments"][0].update(growth_percent=0, gateway_count=2, other_reserved_hosts=1)
    assert size_departments(office)[-1]["required_ips"] == 13
    assert size_departments(office, growth_override=20)[-1]["required_ips"] == 15


@pytest.mark.parametrize(
    "rate,need,suffix,free",
    [
        (30, 14, "224/28", ["10.0.40.240/28"]),
        (31, 15, "224/27", []),
        (35, 15, "224/27", []),
    ],
)
def test_it_boundary(office, rate, need, suffix, free):
    result = plan_vlsm(office, growth_override=rate)
    it = result["allocations"][-1]
    assert it["department"] == "IT"
    assert it["required_ips"] == need
    assert it["subnet"] == "10.0.40." + suffix
    assert result["unallocated"] == free


def test_reuse_small_gap_after_skipping_a_recorded_host(office):
    office["lab_baseline"]["existing_subnets"] += ["10.0.40.7/32"]
    result = plan_vlsm(office)
    assert [g["subnet"] for g in result["allocations"]] == [
        "10.0.40.128/25",
        "10.0.40.64/26",
        "10.0.40.32/27",
        "10.0.40.16/28",
    ]
    assert result["unallocated"] == ["10.0.40.0/30", "10.0.40.4/31", "10.0.40.6/32", "10.0.40.8/29"]


@pytest.mark.parametrize(
    "entries",
    [
        [],
        ["10.0.40.64/28"],
        ["10.0.40.245/32"],
        ["10.0.40.1/32", "10.0.40.0/28"],
        ["10.0.40.240/28", "10.0.40.242/32"],
        ["10.0.40.240/28"] * 2,
    ],
)
def test_no_holes_overlaps_or_addresses_outside_parent(office, entries):
    office["lab_baseline"]["existing_subnets"] += entries
    result = plan_vlsm(office)
    parent = IPv4Network(result["available_block"])
    allocated = [IPv4Network(row["subnet"]) for row in result["allocations"]]
    free = [IPv4Network(block) for block in result["unallocated"]]
    for a, b in combinations(allocated + free, 2):
        assert not a.overlaps(b)
    recorded = {ip for cidr in entries for ip in IPv4Network(cidr)}
    for block in allocated + free:
        assert block.subnet_of(parent)
        assert recorded.isdisjoint(block)
    assert sum(net.num_addresses for net in allocated + free) + len(recorded) == 256


def test_failure_discards_tentative_plan(office):
    original = deepcopy(office)
    with pytest.raises(ValueError, match=r"HR needs 29 usable IPs \(/27\).*No free /27"):
        plan_vlsm(office, growth_override=36)
    assert office == original
    assert plan_vlsm(office)["unallocated"] == ["10.0.40.240/28"]


def test_separate_gaps_cannot_hold_sales(office):
    office["lab_baseline"]["existing_subnets"] = ["10.0.40.1/32", "10.0.40.254/32"]
    with pytest.raises(ValueError, match="Sales.*No free /25"):
        plan_vlsm(office)


@pytest.mark.parametrize(
    "change,field",
    [
        ({"department": " sales "}, "Duplicate department"),
        ({"new_vlan": 40}, "VLAN 40"),
        ({"new_vlan": True}, "new_vlan"),
        ({"new_vlan": 4095}, "new_vlan"),
        ({"new_vlan": 0}, "new_vlan"),
        ({"devices": {"phones": -1}}, "devices.phones"),
        ({"static_printer_count": 1}, "static_printer_count"),
        ({"growth_percent": -5}, "IT: growth_percent"),
        ({"gateway_count": False}, "IT: gateway_count"),
        ({"required_destinations": ["server"]}, "required_destinations"),
    ],
)
def test_invalid_department(office, change, field):
    office["departments"][0].update(change)
    with pytest.raises(ValueError, match=field):
        plan_vlsm(office)


@pytest.mark.parametrize(
    "change,field",
    [
        ({"request": {}}, "either one request"),
        ({"departments": []}, "non-empty list"),
        ({"departments": [None]}, "JSON object"),
        ({"lab_baseline": None}, "lab_baseline"),
        ({"lab_baseline": {"existing_subnets": None}}, "existing_subnets"),
        ({"lab_baseline": {"existing_subnets": ["invalid"]}}, "existing_subnets"),
    ],
)
def test_invalid_project(office, change, field):
    office.update(change)
    with pytest.raises(ValueError, match=field):
        plan_vlsm(office)


def test_cli_keeps_both_files_and_the_default_report(monkeypatch, capsys):
    original = (SALES.read_bytes(), OFFICE.read_bytes())
    for args, expected in [
        ([], "Recommended subnet: 10.0.40.0/25"),
        ([str(OFFICE)], "Unallocated CIDRs: 10.0.40.240/28"),
        ([str(OFFICE), "--growth-percent", "31"], "Unallocated CIDRs: none"),
        ([str(OFFICE), "--available-block", "10.0.50.0/24"], "10.0.50.128/26"),
    ]:
        monkeypatch.setattr(sys, "argv", ["main.py", *args])
        main()
        output = capsys.readouterr().out
        assert expected in output
        if args:
            assert "Company server: Untested" in output
            assert "Internet: Untested" in output
            assert "VLAN availability is unverified" in output
    assert (SALES.read_bytes(), OFFICE.read_bytes()) == original


@pytest.mark.parametrize(
    "args,reason",
    [
        (["--available-block", "10.0.40.0/25"], "Finance needs 55"),
        (["--available-block", "10.0.20.0/24"], "Sales needs 64"),
        (["--growth-percent", "36"], "HR needs 29"),
    ],
)
def test_cli_never_prints_a_partial_proposal(monkeypatch, capsys, args, reason):
    monkeypatch.setattr(sys, "argv", ["main.py", str(OFFICE), *args])
    with pytest.raises(SystemExit) as error:
        main()
    output = capsys.readouterr()
    assert error.value.code == 2
    assert reason in output.err
    assert not output.out
