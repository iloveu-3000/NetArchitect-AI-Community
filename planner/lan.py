"""Select new VLANs, run VLSM and add one DHCP plan per department."""

from copy import deepcopy

from planner.dhcp import plan_dhcp
from planner.request import department_requests
from planner.vlsm import plan_vlsm


def _vlan(value, field: str) -> int:
    if type(value) is not int or not 1 <= value <= 4094:
        raise ValueError(f"{field} must be an integer from 1 to 4094.")
    return value


def _vlan_list(values, field: str) -> list[int]:
    if not isinstance(values, list):
        raise ValueError(f"{field} must be a list of VLAN IDs.")
    return [_vlan(value, field) for value in values]


def _assign_vlans(groups, defaults, single, existing, trunk):
    """Reserve explicit IDs first, then use the candidate list in preference order."""
    native = trunk.get("native_vlan")
    if "native_vlan" in trunk:
        _vlan(native, "native_vlan")
    allowed = _vlan_list(trunk.get("allowed_vlans", []), "allowed_vlans")
    candidates = _vlan_list(defaults.get("vlan_candidates", []), "vlan_candidates")
    choices = {}
    pending = []

    for group in groups:
        name = group["department"].strip()
        settings = defaults if single else group
        if "new_vlan" not in settings:
            pending.append((name, settings))
            continue

        vlan = _vlan(settings["new_vlan"], f"{name}: new_vlan")
        if vlan in existing:
            raise ValueError(f"{name}: VLAN {vlan} already exists in the saved inventory.")
        if vlan == native:
            raise ValueError(f"{name}: VLAN {vlan} is the trunk's native VLAN.")
        if vlan in choices:
            raise ValueError(f"{name}: duplicate proposed VLAN {vlan}.")
        choices[vlan] = ("requested", settings.get("static_printer_count", 0))

    # A trunk list is not an inventory. Avoid reusing its IDs automatically.
    unavailable = set(existing) | set(allowed) | set(choices) | {native}
    for name, settings in sorted(pending, key=lambda pair: pair[0].casefold()):
        for vlan in candidates:
            if vlan not in unavailable:
                settings["new_vlan"] = vlan
                choices[vlan] = ("automatic", settings.get("static_printer_count", 0))
                unavailable.add(vlan)
                break
        else:
            raise ValueError(f"{name}: no free ID in vlan_candidates. Check the inventory.")
    return choices


def _trunk_review(trunk: dict, proposed: set[int]) -> dict | None:
    if "allowed_vlans" not in trunk:
        return None
    allowed = set(trunk["allowed_vlans"])
    return {
        "switch_port": trunk.get("switch_port", "Trunk"),
        "native_vlan": trunk.get("native_vlan"),
        "current": sorted(allowed),
        "missing": sorted(proposed - allowed),
        "proposed": sorted(allowed | proposed),
    }


def plan_lan(project: dict, growth_override=None, block_override=None) -> dict:
    """Keep the inventory and customer input unchanged, even if a later step fails."""
    working = deepcopy(project)
    groups = department_requests(working)
    defaults = working.setdefault("proposed_assumptions", {})
    baseline = working.get("lab_baseline", {})
    if not isinstance(baseline, dict):
        raise ValueError("lab_baseline must be a JSON object.")
    existing = _vlan_list(baseline.get("existing_vlans", []), "existing_vlans")
    trunk = baseline.get("trunk", {})
    if not isinstance(trunk, dict):
        raise ValueError("trunk must be a JSON object.")
    port = baseline.get("candidate_lab_port")
    if port is not None:
        if not isinstance(port, dict) or type(port.get("enabled")) is not bool:
            raise ValueError("candidate_lab_port needs a true or false enabled field.")
        _vlan(port.get("vlan"), "candidate_lab_port.vlan")

    choices = _assign_vlans(groups, defaults, "request" in working, existing, trunk)
    result = plan_vlsm(working, growth_override, block_override)
    for row in result["allocations"]:
        source, fixed = choices[row["vlan"]]
        row["vlan_source"] = source
        row["dhcp"] = plan_dhcp(
            subnet=row["subnet"],
            planned_devices=row["planned_devices"],
            static_printer_count=fixed,
            gateway_count=row["gateway_count"],
            other_reserved_hosts=row["other_reserved_hosts"],
        )

    result["vlan_inventory"] = "No conflict in saved VLAN inventory" if existing else "Unverified"
    result["trunk"] = _trunk_review(trunk, set(choices))
    result["candidate_lab_port"] = port
    return result
