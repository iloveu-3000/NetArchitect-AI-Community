import csv
from datetime import date, timedelta
from io import StringIO
from pathlib import Path

import pytest

from enterprise import advisor, radio
from enterprise import procurement as pc
from enterprise.models import Project
from enterprise.planning import plan_project


def quote(plan, name, price, available=900, days=14):
    rows = list(csv.reader(StringIO(pc.template(plan).decode("utf-8-sig"))))
    for r in rows[1:]:
        r[:7] = [name, "Q-9", date.today(), date.today() + timedelta(days=days), "USD", "1.25", "8"]
        r[-2:] = [price, available]
    s = StringIO()
    csv.writer(s).writerows(rows)
    return s.getvalue()


def test_cost_and_stock():
    doc = Project.model_validate_json(Path("examples/campus.json").read_bytes())
    plan = plan_project(doc)
    a, b = quote(plan, "One", 4, 0), quote(plan, "Two", 8)
    result = pc.compare(pc.Compare(project=doc, sheets=[a, b]), plan)
    first = result["offers"][0]
    assert first["supplier"] == "Two" and first["total"] == round(
        sum(pc.required(plan).values()) * 10 * 1.08, 2
    )
    assert "10.42." not in result["template"]
    for bad in [
        b.replace("Installation and cabling", "Extra"),
        quote(plan, "X", 0),
        quote(plan, "X", 1, days=-1),
    ]:
        with pytest.raises(ValueError):
            pc.compare(pc.Compare(project=doc, sheets=[bad]), plan)
    with pytest.raises(ValueError, match="Duplicate"):
        pc.compare(pc.Compare(project=doc, sheets=[a, a]), plan)


def test_comparison_is_read_only():
    doc = Project.model_validate_json(Path("examples/campus.json").read_bytes())
    doc.acknowledged = True
    before = doc.model_dump()
    report = advisor.alternatives(radio.Study(project=doc, site=1))
    assert report["recommendation"] == "collapsed" and doc.model_dump() == before
    assert report["options"][2]["cost"] > report["options"][1]["cost"]


def test_switch_chain_partition_with_two_gateways():
    doc = Project.model_validate_json(Path("examples/campus.json").read_bytes())
    doc.sites[0].fabric.mode = "branch"
    cases = plan_project(doc)["sites"][0]["fabric"]["cases"]
    assert any(c["split"] and not c["unreachable"] for c in cases if c["kind"] == "Link")
    assert not cases[0]["split"]
