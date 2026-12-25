"""Evaluate voluntary, sanitized field observations against one calculated design."""

import json
from datetime import date
from hashlib import sha256
from math import log10
from typing import Literal

from pydantic import Field, ValidationError

from designer.models import Form
from enterprise import __version__
from enterprise.models import Project
from enterprise.physical import signal
from planner.request import _unique_keys


class Switch(Form):
    device: str = Field(pattern=r"^S[0-9]+-SW[0-9]+$")
    model: str = Field(max_length=70)
    firmware: str = Field(max_length=70)
    access_ports: int | None = Field(ge=0, le=512)
    uplinks: int | None = Field(ge=0, le=128)
    available_poe_w: float | None = Field(ge=0, le=10000)


class Hardware(Form):
    group: str = Field(pattern=r"^S[0-9]+-(edge|ap|firewall|core|distribution)$")
    expected_model: str = Field(max_length=70)
    required: int = Field(ge=1, le=10000)
    observed_model: str = Field(max_length=70)
    observed_count: int | None = Field(ge=0, le=10000)
    firmware: str = Field(max_length=70)


class Reading(Form):
    site: int = Field(ge=1, le=12)
    x: float = Field(ge=0, le=500)
    y: float = Field(ge=0, le=500)
    strongest_dbm: float = Field(ge=-120, le=0)


class Evidence(Form):
    design: str = Field(pattern=r"^[0-9a-f]{64}$")
    measured_on: str = Field(max_length=10)
    witness_ref: str = Field(max_length=64)
    switches: list[Switch] = Field(max_length=96)
    hardware: list[Hardware] = Field(default_factory=list, max_length=60)
    readings: list[Reading] = Field(max_length=2000)
    tests: dict[str, Literal["pending", "pass", "fail"]] = Field(max_length=256)
    customer: Literal["pending", "accepted", "changes requested"]
    feedback: str = Field(max_length=1000)


class Submission(Form):
    project: Project
    text: str = Field(default="", max_length=300000)


def template(doc, plan):
    # Re-validate to normalize integer defaults for float fields across JSON round trips.
    normalized = Project.model_validate(doc).model_dump(mode="json")
    assignments = [(s["block"], s["hardware"]["model"], s["configs"]) for s in plan["sites"]]
    material = json.dumps([__version__, normalized, assignments], sort_keys=True, separators=(",", ":"))
    switches = []
    hardware = []
    equipment = normalized["equipment"]
    tests = {}
    for s in plan["sites"]:
        idx = s["index"]
        for box in s["hardware"]["boxes"]:
            switches.append(
                dict(
                    device=f"S{idx}-SW{box['id']}",
                    model="",
                    firmware="",
                    access_ports=None,
                    uplinks=None,
                    available_poe_w=None,
                )
            )
        mode = normalized["sites"][idx - 1]["fabric"]["mode"]
        edge_count = 2 if s.get("paired") else 1
        for role, qty in [
            ("edge", edge_count),
            ("ap", s["hardware"]["aps"]),
            ("firewall", edge_count),
            ("core", 2 if mode != "branch" else 0),
            ("distribution", 2 if mode == "campus" else 0),
        ]:
            if qty and equipment[role]:
                hardware.append(
                    dict(
                        group=f"S{idx}-{role}",
                        expected_model=equipment[role],
                        required=qty,
                        observed_model="",
                        observed_count=None,
                        firmware="",
                    )
                )
        checks = [
            "edge hardware and firmware",
            "gateway and policy",
            "rollback",
            "power, cooling and cable paths",
            "support lifecycle, licences and software compatibility",
            "independent disposition of all planning warnings",
        ]
        if s["hardware"].get("backbone"):
            checks.extend(
                ["core and distribution SKU, firmware and optics", "spanning tree and LACP convergence"]
            )
        if doc.get("equipment", {}).get("firewall"):
            checks.append("firewall throughput and service policy")
        if any(r["dhcp"]["dynamic_clients"] for r in s["allocations"]):
            checks.append("DHCP and DNS")
        if s["hardware"]["aps"]:
            checks.append("AP hardware, roaming and load")
        if s.get("paired"):
            checks.append("gateway failover and lease continuity")
        if s.get("ipv6"):
            checks.append("IPv6 reachability and policy parity")
        tests.update({f"S{idx} {name}": "pending" for name in checks})
    if plan["links"]:
        tests[
            "WAN routing and failover" if doc.get("backup") or doc.get("edge_pair") else "WAN routing"
        ] = "pending"
    return dict(
        design=sha256(material.encode()).hexdigest(),
        measured_on="",
        witness_ref="",
        switches=switches,
        hardware=hardware,
        readings=[],
        tests=tests,
        customer="pending",
        feedback="",
    )


def evaluate(doc, plan, text=""):
    blank = template(doc.model_dump(mode="json"), plan)
    if not text:
        return blank
    try:
        evidence = Evidence.model_validate(json.loads(text, object_pairs_hook=_unique_keys))
    except ValidationError as error:
        issue = error.errors()[0]
        raise ValueError("Check field evidence · " + " / ".join(map(str, issue["loc"]))) from None
    except (ValueError, RecursionError):
        raise ValueError("Use the exported field template with unique JSON keys.") from None
    if evidence.design != blank["design"]:
        raise ValueError(
            "Field evidence belongs to a different plan or software version. Recheck the current design."
        )
    if set(evidence.tests) != set(blank["tests"]):
        raise ValueError("Keep all required test names from the template.")
    actual = {s.device: s for s in evidence.switches}
    if len(actual) != len(evidence.switches) or set(actual) != {s["device"] for s in blank["switches"]}:
        raise ValueError("Include each planned switch exactly once.")
    issues = list(plan["errors"])
    groups = {row.group: row for row in evidence.hardware}
    if len(groups) != len(evidence.hardware) or set(groups) != {
        row["group"] for row in blank["hardware"]
    }:
        raise ValueError("Include each named hardware group exactly once.")
    for row in blank["hardware"]:
        actual_group = groups[row["group"]]
        if (actual_group.expected_model, actual_group.required) != (
            row["expected_model"],
            row["required"],
        ):
            raise ValueError("Keep the planned model and quantity unchanged.")
        if (
            actual_group.observed_model.casefold() != actual_group.expected_model.casefold()
            or actual_group.observed_count != actual_group.required
            or not actual_group.firmware
        ):
            issues.append(
                f"{actual_group.group} · Verify {actual_group.required} × {actual_group.expected_model} and record firmware."
            )
    if not evidence.measured_on or not evidence.witness_ref:
        issues.append("Supply an observation date and an internal witness reference.")
    elif date.fromisoformat(evidence.measured_on) > date.today():
        raise ValueError("Observation dates cannot be in the future.")
    issues.extend(f"{key} · {value}" for key, value in evidence.tests.items() if value != "pass")
    if evidence.customer != "accepted" or not evidence.feedback:
        issues.append("Record customer acceptance and feedback.")
    metrics = []
    if any(r.site > len(plan["sites"]) for r in evidence.readings):
        raise ValueError("Unknown site number in RF readings.")
    for site, office in zip(plan["sites"], doc.sites, strict=True):
        idx = site["index"]
        hw = site["hardware"]
        for box in hw["boxes"]:
            tag = f"S{idx}-SW{box['id']}"
            seen = actual[tag]
            if seen.model.upper() != hw["model"].upper() or not seen.firmware:
                issues.append(f"{tag} · Confirm {hw['model']} and record the installed firmware.")
            uplinks = 2 if site["paired"] or box["id"] < hw["count"] else 1
            for name, value, required in [
                ("access ports", seen.access_ports, hw["width"]),
                ("usable uplinks", seen.uplinks, uplinks),
                ("PoE capacity W", seen.available_poe_w, box["required"]),
            ]:
                if value is None or value < required:
                    issues.append(f"{tag} · Verify at least {required} {name}.")
        readings = [r for r in evidence.readings if r.site == idx]
        if not site["rf"]:
            if readings:
                raise ValueError("Add floor dimensions and APs before checking readings.")
            if hw["aps"]:
                issues.append(f"S{idx} · Add a measured floor and wireless survey.")
            continue
        if len({(r.x, r.y) for r in readings}) != len(readings):
            raise ValueError("Use one reading per distinct location on each floor.")
        if len(readings) < 3:
            issues.append(
                f"S{idx} · Supply at least three distinct wireless samples for a basic comparison."
            )
        if not readings:
            continue
        rules = office.physical
        errors = []
        for r in readings:
            if r.x > office.length or r.y > office.width:
                raise ValueError("Measurement lies outside this floor.")
            at_one = rules.eirp - (32.45 + 20 * log10(float(rules.band)))
            predicted = max(signal(ap, r.x, r.y, rules, at_one) for ap in site["floor"])
            errors.append(r.strongest_dbm - predicted)
        below = sum(r.strongest_dbm < rules.threshold for r in readings)
        mae = sum(map(abs, errors)) / len(errors)
        if below or mae > 6:
            issues.append(f"S{idx} · Review weak samples or prediction error over 6 dB.")
        metrics.append(
            dict(
                site=idx,
                samples=len(errors),
                below_target=below,
                mean_absolute_error_db=round(mae, 2),
                measured_minus_predicted_db=round(sum(errors) / len(errors), 2),
            )
        )
    return dict(
        design=blank["design"],
        status="Follow up" if issues else "Evidence complete for engineer review",
        issues=issues,
        wireless=metrics,
        hardware_groups=len(groups),
        access_switches=len(actual),
        tests_passed=sum(result == "pass" for result in evidence.tests.values()),
        tests_required=len(evidence.tests),
        customer=evidence.customer,
        measured_on=evidence.measured_on,
    )
