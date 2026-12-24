"""Read one department or a list of departments from a customer JSON file."""

import json
from pathlib import Path


def read_request(path: Path) -> dict:
    """Return the validated request section, including any destination details."""
    project = read_project(path)
    if "request" not in project:
        raise ValueError("Use read_project for a list of departments.")
    return project["request"]


def read_project(path: Path) -> dict:
    """Read once and keep the customer's inventory separate from planning assumptions."""
    text = path.read_text(encoding="utf-8-sig")
    data = json.loads(text, object_pairs_hook=_unique_keys)

    department_requests(data)
    return data


def department_requests(data: dict) -> list[dict]:
    """Give the planner the same list shape for single and multi-LAN inputs."""
    if not isinstance(data, dict) or len({"request", "departments"}.intersection(data)) != 1:
        raise ValueError("Supply either one request or a departments list.")
    assumptions = data.get("proposed_assumptions", {})
    if not isinstance(assumptions, dict):
        raise ValueError("proposed_assumptions must be a JSON object.")

    if "request" in data:
        _validate_request(data["request"], "request", assumptions)
        return [data["request"]]

    groups = data["departments"]
    if not isinstance(groups, list) or not groups:
        raise ValueError("departments must be a non-empty list.")
    for index, group in enumerate(groups):
        _validate_request(group, f"departments[{index}]", group)
    return groups


def _validate_request(request: dict, field: str, settings: dict) -> None:
    if not isinstance(request, dict):
        raise ValueError(f"{field} must be a JSON object.")

    department = request.get("department")
    if not isinstance(department, str) or not department.strip():
        raise ValueError(f"{field}.department must be a non-empty name.")

    devices = request.get("devices")
    if not isinstance(devices, dict) or not devices:
        raise ValueError(f"{field}.devices must list at least one device type.")

    for name, count in devices.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"Every device type in {field} needs a name.")
        # In Python, True and False can act like 1 and 0. Reject them as counts.
        if type(count) is not int or count < 0:
            raise ValueError(f"{field}.devices.{name} must be a whole number of 0 or more.")

    if not any(devices.values()):
        raise ValueError(f"{field}.devices must include at least one device.")

    # A fixed printer is already included in the device count.
    fixed = settings.get("static_printer_count", 0)
    if type(fixed) is not int or not 0 <= fixed <= devices.get("printers", 0):
        raise ValueError(
            f"{field} static_printer_count must be a whole number from 0 to the printer count."
        )


def _unique_keys(pairs: list) -> dict:
    """Catch repeated JSON keys before one device count replaces another."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key '{key}'. Enter each field once.")
        result[key] = value
    return result
