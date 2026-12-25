import json
from pathlib import Path

import pytest

from enterprise.models import Project
from enterprise.planning import plan_project
from enterprise.validation import simulate
from labs.failover import select_project


def example():
    doc = Project.model_validate_json(Path("examples/campus.json").read_bytes())
    doc.acknowledged = True
    return doc


@pytest.mark.parametrize(
    "name,old,new",
    [
        ("S1-SW1.cfg", "allowed vlan 99,110,120", "allowed vlan 99,120"),
        ("S1-R1.cfg", "deny ip any", "permit ip any"),
        ("S1-R1.cfg", "ip helper-address", "wrong command"),
        ("S1-R2.cfg", "standby 120 ip", "missing gateway"),
        ("S1-R2-OSPF-reference.cfg", "ip ospf cost 100", "ip ospf cost 7"),
    ],
)
def test_damaged_drafts(name, old, new):
    doc = example()
    plan = plan_project(doc)
    assert not plan["errors"]
    files = plan["sites"][0]["configs"]
    assert old in files[name]
    files[name] = files[name].replace(old, new)
    assert simulate(doc, plan)["counts"]["Blocked"] >= 1


def test_dynamic_branch(tmp_path):
    doc = example()
    branch = doc.sites[1].model_copy(deep=True)
    branch.name = "West depot"
    doc.sites.append(branch)
    doc.budget = 0
    path = tmp_path / "project.json"
    path.write_text(doc.model_dump_json(), encoding="utf8")
    plan, links = select_project(path, 3)
    assert len(links) == 2 and all(x["spoke"] == 3 for x in links)
    assert plan["simulation"]["lab_branches"] == [2, 3]
    with pytest.raises(ValueError):
        select_project(path, 4)
    with pytest.raises(ValueError):
        select_project("examples/meridian-studio.json")
    print(json.dumps(plan["summary"]))


def test_summary_never_hides_hard_limits():
    doc = example()
    for length, blocked in [(300, False), (301, True)]:
        doc.sites[0].fabric.longest_m = length
        plan = plan_project(doc)
        assert bool(plan["errors"]) == blocked == any(not item["passed"] for item in plan["audit"])
        assert plan["simulation"]["blockers"] == plan["errors"]
