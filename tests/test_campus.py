import json
from io import BytesIO
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
from zipfile import ZipFile

import pytest
from pydantic import ValidationError

from enterprise import catalogue, fabric, planning
from enterprise.handover import handover
from enterprise.models import Project


@pytest.fixture
def doc():
    return Project.model_validate_json(Path("examples/campus.json").read_bytes())


@pytest.mark.parametrize("layout,count,optics", [("collapsed", 2, 4), ("campus", 4, 16)])
def test_architecture(doc, layout, count, optics):
    doc.sites[0].fabric.mode = layout
    plan = planning.plan_project(doc)
    assert not plan["errors"]
    site = plan["sites"][0]
    hw = site["hardware"]
    assert len(hw["backbone"]) == count
    assert site["fabric"]["optic_count"] == optics
    assert len(hw["management"]) == hw["count"] + hw["aps"] + count
    network = IPv4Network(next(a["subnet"] for a in site["allocations"] if a["infra"]))
    assert all(IPv4Address(m["ip"]) in network for m in hw["management"])
    assert hw["count"] >= 2
    assert (
        sum(row["total"] for s in plan["sites"] for row in s["hardware"]["bom"])
        == plan["summary"]["cost"]
    )
    for case in site["fabric"]["cases"]:
        assert case["unreachable"] == ([case["key"]] if case["key"].startswith("SW") else [])
    site["fabric"]["links"] = [e for e in site["fabric"]["links"] if e["a"] != "R1"]
    assert not fabric.audit(site)[1]["passed"]


def test_limits(doc):
    doc.sites[0].fabric.longest_m = 301
    doc.sites[0].physical.band = "6"
    doc.sites[0].mbps = 999
    doc.equipment.firewall = "FG-70F"
    doc.budget = 4000
    errors = planning.plan_project(doc)["errors"]
    for phrase in ("does not support", "threat-protection", "budget", "300 m"):
        assert any(phrase in e for e in errors)
    doc.sites[0].fabric.medium = "OS2"
    assert not any("10G limit" in e for e in planning.plan_project(doc)["errors"])


def test_catalogue_roles(doc):
    assert len(catalogue.INVENTORY) == 18
    for model, row in catalogue.INVENTORY.items():
        assert row["source"].startswith("https://")
        if row["role"] != "ap":
            with pytest.raises(ValidationError):
                catalogue.Equipment(ap=model)
    doc.edge_pair = False
    with pytest.raises(ValueError, match="paired edge"):
        planning.plan_project(doc)


def test_export(doc):
    plan = planning.plan_project(doc)
    raw = handover(
        dict(project_id=0, number=0, status="Draft", payload=doc.model_dump(), output=plan, events=[])
    )
    with ZipFile(BytesIO(raw)) as z:
        assert {"interconnects.csv", "failure-analysis.csv", "switching-inventory.csv"} <= set(
            z.namelist()
        )
        assert b"S1-C" not in z.read("proposal.html")
        assert json.loads(z.read("evidence.json"))["output"]["sites"][0]["fabric"]["mode"] == "campus"
