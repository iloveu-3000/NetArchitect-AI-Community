from pathlib import Path

import pytest
from pydantic import ValidationError

from enterprise.models import Project
from enterprise.planning import plan_project
from enterprise.radio import study


def test_load_and_survey():
    doc = Project.model_validate_json(Path("examples/paired-office.json").read_bytes())
    office = doc.sites[0]
    before = plan_project(doc)["sites"][0]
    office.physical.offset_db = -4
    after = plan_project(doc)["sites"][0]
    assert after["rf"]["cells"][1][2] == pytest.approx(before["rf"]["cells"][1][2] - 4)
    office.physical.client_mbps = 10
    with pytest.raises(ValidationError):
        Project.model_validate(doc.model_dump())
    office.physical.ap_goodput = 80
    result = plan_project(doc)["sites"][0]
    assert result["traffic"] == dict(active=35, peak=350, per_ap=80, needed=5)
    assert result["hardware"]["aps"] == 5


def test_suggestions():
    doc = Project.model_validate_json(Path("examples/paired-office.json").read_bytes())
    office = doc.sites[0]
    office.positions = {"1": [2, 2], "2": [3, 2], "3": [4, 2]}
    site = plan_project(doc)["sites"][0]
    proposal = study(site, office)
    assert proposal["after"] > proposal["before"] and proposal["move"]["cable_m"] <= 90
    assert office.positions["1"] == [2, 2]
    move = proposal["move"]
    office.positions[str(move["ap"])] = [move["x"], move["y"]]
    assert plan_project(doc)["sites"][0]["rf"]["usable"] == proposal["after"]
