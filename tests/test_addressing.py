"""Check device growth separately from gateway and reserved IPs."""

import json
import sys
from pathlib import Path

import pytest

from main import main
from planner.addressing import calculate_demand

SALES_FILE = Path(__file__).resolve().parents[1] / "examples" / "sales-request.json"


def test_sales_address_demand():
    result = calculate_demand(current_devices=52, growth_percent=20, gateway_count=1)
    assert result["extra_devices"] == 11
    assert result["planned_devices"] == 63
    assert result["required_ips"] == 64


@pytest.mark.parametrize(
    "devices, percent, extra, required",
    [
        (52, 0, 0, 53),
        (50, 20, 10, 61),
        (51, 20, 11, 63),
        (52, 25, 13, 66),
        (67, 20, 14, 82),
        (1, 1, 1, 3),
        (8, 12.5, 1, 10),
        (100, 7.1, 8, 109),
        (500, 1.1, 6, 507),
        (1000, 1.1, 11, 1012),
    ],
)
def test_round_up_only_when_needed(devices, percent, extra, required):
    result = calculate_demand(devices, percent, gateway_count=1)
    assert result["extra_devices"] == extra
    assert result["required_ips"] == required


def test_growth_applies_to_endpoints_only():
    result = calculate_demand(50, 20, gateway_count=2, other_reserved_hosts=3)
    assert result["extra_devices"] == 10
    assert result["planned_devices"] == 60
    assert result["required_ips"] == 65


@pytest.mark.parametrize(
    "field, value",
    [
        ("current_devices", 0),
        ("current_devices", True),
        ("growth_percent", -1),
        ("growth_percent", True),
        ("growth_percent", "20"),
        ("growth_percent", float("inf")),
        ("growth_percent", float("nan")),
        ("gateway_count", -1),
        ("gateway_count", 1.5),
        ("gateway_count", False),
        ("other_reserved_hosts", -2),
        ("other_reserved_hosts", 2.5),
    ],
)
def test_invalid_inputs_name_the_field(field, value):
    inputs = {"current_devices": 52, "growth_percent": 20, "gateway_count": 1}
    inputs[field] = value
    with pytest.raises(ValueError, match=field):
        calculate_demand(**inputs)


def test_growth_override_leaves_original_request_unchanged(monkeypatch, capsys):
    before = SALES_FILE.read_bytes()
    for args, expected in [(["--growth-percent", "0"], 53), ([], 64)]:
        monkeypatch.setattr(sys, "argv", ["main.py", *args])
        main()
        assert f"Usable IP addresses required: {expected}" in capsys.readouterr().out
    assert SALES_FILE.read_bytes() == before


def test_custom_assumptions_and_fixed_printers(tmp_path, monkeypatch, capsys):
    data = json.loads(SALES_FILE.read_text(encoding="utf-8"))
    data["proposed_assumptions"].update(growth_percent=25, gateway_count=2, other_reserved_hosts=3)
    path = tmp_path / "changed.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["main.py", str(path)])
    main()
    output = capsys.readouterr().out
    assert "Extra devices: 13" in output
    assert "Usable IP addresses required: 70" in output


@pytest.mark.parametrize(
    "field, value",
    [("static_printer_count", 3), ("growth_percent", None), ("gateway_count", "1")],
)
def test_bad_project_stops_before_reporting_a_total(tmp_path, monkeypatch, capsys, field, value):
    data = json.loads(SALES_FILE.read_text(encoding="utf-8"))
    data["proposed_assumptions"][field] = value
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["main.py", str(path)])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    captured = capsys.readouterr()
    assert field in captured.err
    assert not captured.out


def test_inventory_without_assumptions_keeps_lesson_two_output(tmp_path, monkeypatch, capsys):
    path = tmp_path / "inventory.json"
    request = {"department": "Finance", "devices": {"desktops": 8}}
    path.write_text(json.dumps({"request": request}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["main.py", str(path)])
    main()
    output = capsys.readouterr().out
    assert "Total devices: 8" in output
    assert "Inventory only" in output
    assert "Usable IP addresses required" not in output
