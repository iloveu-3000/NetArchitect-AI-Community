"""Check gateway and fixed-IP exclusions, DHCP capacity and VLAN choices."""

import sys
from copy import deepcopy
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path

import pytest

from main import main
from planner.dhcp import plan_dhcp
from planner.lan import plan_lan
from planner.request import read_project

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
SALES = EXAMPLES / "sales-request.json"
OFFICE = EXAMPLES / "office-lan.json"


@pytest.fixture
def office():
    return read_project(OFFICE)


def test_sales_matches_phase_one_design():
    plan = plan_lan(read_project(SALES))
    sales = plan["allocations"][0]
    assert sales["vlan"] == 40
    assert sales["vlan_source"] == "requested"
    assert sales["planned_devices"] == 63
    assert sales["required_ips"] == 64
    assert sales["dhcp"] == {
        "default_gateway": "10.0.40.1",
        "gateway_range": ("10.0.40.1", "10.0.40.1"),
        "fixed_printers": ("10.0.40.2", "10.0.40.3"),
        "other_reserved": None,
        "excluded": ("10.0.40.1", "10.0.40.3"),
        "dhcp_start": "10.0.40.4",
        "dhcp_end": "10.0.40.126",
        "lease_capacity": 123,
        "dynamic_clients": 61,
        "spare_leases": 62,
    }
    assert [check["status"] for check in sales["checks"]] == ["Untested", "Untested"]


def test_p6_trunk_list_does_not_prove_vlan_availability():
    result = plan_lan(read_project(SALES))
    assert result["vlan_inventory"] == "Unverified"
    assert result["trunk"] == {
        "switch_port": "SW1 Gi0/1",
        "current": [10, 20, 30, 99],
        "missing": [40],
        "proposed": [10, 20, 30, 40, 99],
        "native_vlan": 999,
    }
    assert result["candidate_lab_port"] == {
        "name": "SW1 Fa0/16",
        "enabled": False,
        "vlan": 999,
    }


def test_office_automatic_vlans_and_ranges(office):
    result = plan_lan(office)
    assert result["vlan_inventory"] == "No conflict in saved VLAN inventory"
    assert result["trunk"]["missing"] == [40, 50, 60, 70]
    assert result["trunk"]["proposed"] == [10, 20, 30, 40, 50, 60, 70, 99]
    rows = []
    for row in result["allocations"]:
        pool = row["dhcp"]
        rows.append(
            (
                row["department"],
                row["vlan"],
                row["vlan_source"],
                pool["default_gateway"],
                pool["dhcp_start"],
                pool["dhcp_end"],
                pool["lease_capacity"],
                pool["dynamic_clients"],
                pool["spare_leases"],
            )
        )
    assert rows == [
        ("Sales", 40, "requested", "10.0.40.1", "10.0.40.4", "10.0.40.126", 123, 61, 62),
        ("Finance", 50, "automatic", "10.0.40.129", "10.0.40.131", "10.0.40.190", 60, 53, 7),
        ("HR", 60, "automatic", "10.0.40.193", "10.0.40.195", "10.0.40.222", 28, 23, 5),
        ("IT", 70, "automatic", "10.0.40.225", "10.0.40.226", "10.0.40.238", 13, 12, 1),
    ]


def test_repeatable_after_reordering_preserves_inputs(office):
    original = deepcopy(office)
    first = plan_lan(office)
    assert office == original
    office["departments"].reverse()
    assert plan_lan(office) == first
    assert plan_lan(read_project(EXAMPLES / "office-vlsm.json"))["vlan_inventory"] == "Unverified"


@pytest.mark.parametrize("growth", [0, 17, 20, 30, 31, 35])
def test_every_host_accounted_for_exactly_once(office, growth):
    result = plan_lan(office, growth_override=growth)
    for row in result["allocations"]:
        net = IPv4Network(row["subnet"])
        pool = row["dhcp"]
        start, end = IPv4Address(pool["dhcp_start"]), IPv4Address(pool["dhcp_end"])
        excluded_start, excluded_end = map(IPv4Address, pool["excluded"])
        assert net.network_address + 1 == excluded_start <= excluded_end < start
        assert start == excluded_end + 1
        assert end == net.broadcast_address - 1
        assert int(end) - int(start) + 1 == pool["lease_capacity"]
        assert pool["spare_leases"] == row["spare_addresses"] >= 0


def test_p4_explicit_conflict_fails_instead_of_renumbering(office):
    office["departments"][2]["new_vlan"] = 20
    original = deepcopy(office)
    with pytest.raises(ValueError, match="Sales: VLAN 20 already exists"):
        plan_lan(office)
    assert office == original


def test_explicit_ids_precede_automatic_choices(office):
    office["departments"][0]["new_vlan"] = 50
    office["lab_baseline"]["existing_vlans"].append(60)
    rows = plan_lan(office)["allocations"]
    assert {r["department"]: r["vlan"] for r in rows} == {"IT": 50, "Sales": 40, "Finance": 70, "HR": 80}


def test_duplicate_vlan_is_rejected(office):
    office["departments"][1]["new_vlan"] = 40
    with pytest.raises(ValueError, match="duplicate proposed VLAN 40"):
        plan_lan(office)


def test_trunk_without_inventory_is_only_a_hint_for_automatic_selection(office):
    del office["lab_baseline"]["existing_vlans"]
    office["proposed_assumptions"]["vlan_candidates"] = [999, 20, 40, 50, 60, 70]
    result = plan_lan(office)
    assert result["vlan_inventory"] == "Unverified"
    assert [row["vlan"] for row in result["allocations"]] == [40, 50, 60, 70]
    office["departments"][2]["new_vlan"] = 999
    with pytest.raises(ValueError, match="native VLAN"):
        plan_lan(office)


def test_single_department_automatic_choice_and_missing_trunk():
    sales = read_project(SALES)
    del sales["proposed_assumptions"]["new_vlan"]
    sales["proposed_assumptions"]["vlan_candidates"] = [70, 80]
    del sales["lab_baseline"]
    result = plan_lan(sales)
    assert result["allocations"][0]["vlan"] == 70
    assert result["allocations"][0]["dhcp"]["dynamic_clients"] == 61
    assert result["trunk"] is None
    assert result["vlan_inventory"] == "Unverified"


def test_exhausted_candidates_leave_no_partial_changes(office):
    office["proposed_assumptions"]["vlan_candidates"] = [20, 40, 50, 50, 60]
    original = deepcopy(office)
    with pytest.raises(ValueError, match="IT: no free ID"):
        plan_lan(office)
    assert office == original


@pytest.mark.parametrize("invalid", [20, "20", [True], [0], [4095], None])
def test_invalid_vlan_inventory(office, invalid):
    office["lab_baseline"]["existing_vlans"] = invalid
    with pytest.raises(ValueError, match="existing_vlans"):
        plan_lan(office)


def test_survives_subnet_move_and_multiple_exclusions():
    plan = plan_dhcp(
        "10.0.40.128/26", 20, static_printer_count=2, gateway_count=2, other_reserved_hosts=3
    )
    assert plan["gateway_range"] == ("10.0.40.129", "10.0.40.130")
    assert plan["fixed_printers"] == ("10.0.40.131", "10.0.40.132")
    assert plan["other_reserved"] == ("10.0.40.133", "10.0.40.135")
    assert plan["dhcp_start"] == "10.0.40.136"
    assert plan["lease_capacity"] == 55
    assert plan["dynamic_clients"] == 18


def test_one_lease_and_no_leases_are_different():
    plan = plan_dhcp("10.0.40.0/30", 1)
    assert plan["dhcp_start"] == plan["dhcp_end"] == "10.0.40.2"
    assert plan["lease_capacity"] == 1
    fixed = plan_dhcp("10.0.40.0/30", 1, static_printer_count=1)
    assert fixed["dhcp_start"] is None and fixed["dhcp_end"] is None
    assert fixed["lease_capacity"] == fixed["dynamic_clients"] == 0


def test_no_gateway_does_not_reserve_an_address():
    plan = plan_dhcp("10.0.40.0/30", 2, gateway_count=0)
    assert plan["default_gateway"] is None
    assert plan["excluded"] is None
    assert plan["dhcp_start"] == "10.0.40.1"
    assert plan["lease_capacity"] == 2


def test_capacity_shortage_is_reported():
    with pytest.raises(ValueError, match="short by 1"):
        plan_dhcp("10.0.40.0/28", 14)


@pytest.mark.parametrize(
    "change",
    [
        {"subnet": "10.0.40.1/25"},
        {"subnet": "10.0.40.0/31"},
        {"planned_devices": -1},
        {"gateway_count": True},
        {"static_printer_count": 11},
        {"other_reserved_hosts": 1.5},
    ],
)
def test_invalid_dhcp_input(change):
    args = {"subnet": "10.0.40.0/25", "planned_devices": 10}
    with pytest.raises(ValueError):
        plan_dhcp(**{**args, **change})


def test_cli_office_and_single_department(monkeypatch, capsys):
    saved = SALES.read_bytes(), OFFICE.read_bytes()
    for args, expected in [
        (["--vlan-dhcp"], "Missing on trunk: 40\n"),
        ([str(OFFICE)], "VLAN ID: automatic"),
        ([str(OFFICE), "--growth-percent", "30"], "13 planned | 0 spare"),
        ([str(OFFICE), "--growth-percent", "31"], "10.0.40.226 - 10.0.40.254"),
        (["--vlan-dhcp", "--available-block", "10.0.50.0/24"], "10.0.50.4 - 10.0.50.126"),
    ]:
        monkeypatch.setattr(sys, "argv", ["main.py", *args])
        main()
        text = capsys.readouterr().out
        assert expected in text
        assert "Review SW1 Fa0/16: disabled in VLAN 999" in text
        assert "Company server: Untested" in text
        assert "Offline proposal only" in text
    assert saved == (SALES.read_bytes(), OFFICE.read_bytes())


def test_cli_never_reports_incomplete_pools(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["main.py", str(OFFICE), "--growth-percent", "36"])
    with pytest.raises(SystemExit) as error:
        main()
    captured = capsys.readouterr()
    assert error.value.code == 2
    assert "HR needs 29" in captured.err
    assert not captured.out
