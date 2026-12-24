"""Version 4 checks run offline with fictional inputs and disposable databases."""

import json
import secrets
from base64 import b64decode
from datetime import date, timedelta
from io import BytesIO
from zipfile import ZipFile

import pytest
import yaml
from fastapi.testclient import TestClient
from pydantic import ValidationError

from enterprise import advisor, intake, models, physical, planning, server, supply
from planner import control


@pytest.fixture
def doc():
    project = models.Project(**intake.extract(intake.EXAMPLE)["draft"], acknowledged=True, edition=4)
    project.sites[0].length = 20
    project.sites[0].width = 15
    return project


@pytest.fixture
def client(tmp_path):
    with TestClient(server.create_app(tmp_path / "design.db")) as c:
        yield c


def identity(c, name, role):
    password = secrets.token_urlsafe(24)
    control.register(c.app.state.control_engine, name, role, password)
    r = c.post("/api/login", json=dict(name=name, password=password))
    return {"Authorization": "Bearer " + r.json()["token"]}


def csv_text(end=45):
    today = date.today()
    lines = [",".join(supply.HEADER)]
    for key, sku, price in zip(
        supply.SLOTS,
        ["C9200L-24P-4G", "C9200L-48P-4G", "R500", "R1000", "APX"],
        ["750.99", "1200", "600", "800", "200.50"],
    ):
        lines.append(
            f"Demo Supply,Q123,{today - timedelta(days=3)},{today + timedelta(days=end)},SGD,{key},{sku},{price}"
        )
    return "\n".join(lines)


@pytest.mark.parametrize("code", list(supply.PROFILES))
def test_equipment(doc, code):
    doc.vendor = supply.PROFILES[code]["vendor"]
    doc.series = code
    if code.startswith("DATA-"):
        with pytest.raises(ValueError, match="Choose a PoE"):
            planning.plan_project(doc)
        return
    plan = planning.plan_project(doc)
    assert not plan["errors"]
    site = plan["sites"][0]
    expected = (
        (890 if code.endswith("-PF") else 505)
        if code.startswith("9300L")
        else (370 if code.endswith("-PL") else 740)
    )
    assert site["hardware"]["budget"] == expected
    assert site["hardware"]["model"] == supply.PROFILES[code]["parts"][1]["sku"]
    if doc.vendor == "Juniper":
        text = site["configs"]["S1-SW1.set"]
        assert "set interfaces ge-0/0/0" in text and "set interfaces ge-0/0/47 disable" in text
        assert "set interfaces irb unit 99 family inet address 10.42.0.194/29" in text
        assert not any("-SW" in path and path.endswith(".cfg") for path in site["configs"])


def test_power_changes_selection(doc):
    for d in doc.sites[0].departments:
        for device in d.items:
            if device.kind == "phone":
                device.watts = 15
    assert planning.plan_project(doc)["sites"][0]["hardware"]["count"] == 1
    doc.series = "4G-PL"
    assert planning.plan_project(doc)["sites"][0]["hardware"]["count"] == 2


def test_quotes_and_repricing(doc, client):
    r = client.post("/api/quote", json=dict(code="4G", text=csv_text()))
    assert r.status_code == 200
    offer = r.json()["offer"]
    draft = doc.model_dump()
    draft.update(offer=offer, quote=offer["reference"], quoted_on=offer["issued"])
    draft["catalog"].update(r.json()["prices"])
    p = client.post("/api/preview", json=draft).json()
    assert p["summary"]["cost"] == 4353.99
    assert p["sites"][0]["hardware"]["bom"][0]["item"] == "R500"
    draft["sites"][1]["mbps"] = 750
    fast = client.post("/api/preview", json=draft).json()
    assert fast["sites"][0]["hardware"]["bom"][0]["item"] == "R1000"
    assert fast["summary"]["cost"] == 4753.99
    draft["catalog"]["ap"] += 1
    assert client.post("/api/preview", json=draft).status_code == 422


@pytest.mark.parametrize(
    "before,after",
    [
        ("SGD", "USD"),
        ("750.99", "750.999"),
        ("750.99", "-1"),
        ("switch24", "ap"),
        ("C9200L-48P-4G", "INVALID"),
        ("APX", "=1"),
        ("supplier", "vendor"),
    ],
)
def test_bad_sheet(before, after, client):
    assert (
        client.post(
            "/api/quote", json=dict(code="4G", text=csv_text().replace(before, after))
        ).status_code
        == 422
    )


def test_expired(client):
    assert client.post("/api/quote", json=dict(code="4G", text=csv_text(-1))).status_code == 422


def test_physical(doc):
    site = doc.sites[0]
    before = planning.plan_project(doc)["sites"][0]
    rack = before["rack"]
    assert rack["used"] == 4 and len(rack["cables"]) == before["hardware"]["ports"]
    assert len({c["panel"] for c in rack["cables"]}) == len(rack["cables"])
    site.physical.walls = [physical.Wall(x=1, y=0, end_x=1, end_y=15, loss=30)]
    after = planning.plan_project(doc)["sites"][0]
    assert after["rf"]["cells"][0][0] == pytest.approx(before["rf"]["cells"][0][0] - 30)
    assert after["rf"]["coverage"] < before["rf"]["coverage"]
    site.physical.rack_u = 2
    assert any("Need 4U" in e for e in planning.plan_project(doc)["errors"])
    site.physical.rack_x = 21
    with pytest.raises(ValidationError):
        models.Project(**doc.model_dump())


def test_length_blocks_customer(doc, client):
    doc.sites[0].length = 100
    result = client.post("/api/preview", json=doc.model_dump()).json()
    assert any("90 m" in e for e in result["errors"])
    assert client.post("/api/draft?customer=true", json=doc.model_dump()).status_code == 409


def test_handover(doc, client):
    def download(suffix):
        result = client.post("/api/draft" + suffix, json=doc.model_dump()).json()
        return ZipFile(BytesIO(b64decode(result["archive"])))

    with download("?customer=true") as customer:
        assert customer.namelist() == ["proposal.html"]
        body = customer.read("proposal.html").decode()
        assert (
            "10.42." not in body
            and doc.brief not in body
            and "5,380.00" not in body
            and "Quantities only" in body
        )
    with download("") as archive:
        assert archive.testzip() is None
        assert {"proposal.html", "cables.csv", "rack.csv", "rf-samples.csv", "drafts/S1-SW1.cfg"} <= set(
            archive.namelist()
        )
        for i in (1, 2):
            g = json.loads(archive.read(f"labs/S{i}/S{i}-VLANs.gns3"))["topology"]
            assert {n["node_type"] for n in g["nodes"]} == {"ethernet_switch", "vpcs"}
            ids = {n["node_id"] for n in g["nodes"]}
            endpoints = [(e["node_id"], e["port_number"]) for link in g["links"] for e in link["nodes"]]
            assert all(n in ids for n, _ in endpoints) and len(set(endpoints)) == len(endpoints)
            lab = yaml.safe_load(archive.read(f"labs/S{i}/trunk.yaml"))
            assert lab["lab"]["version"] == "0.1.0"
            for side in ("1", "2"):
                link = lab["links"][0]
                node = next(n for n in lab["nodes"] if n["id"] == link["n" + side])
                assert link["i" + side] in {iface["id"] for iface in node["interfaces"]}
                assert "GigabitEthernet0/0" in node["configuration"]


def test_ranked_advice(doc, client, monkeypatch):
    calls = []

    def send(body, model):
        calls.append(json.dumps(body))
        return model(first="cost", second="power"), {}

    monkeypatch.setattr(advisor.gem, "send_structured_request", send)
    monkeypatch.setenv("NA_ENABLE_GEMINI", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    headers = identity(client, "designer", "engineer")
    body = dict(project=doc.model_dump(), question="What would the cable runs require?", site=1)
    assert client.post("/api/advice", json=body).json()["findings"][0]["topic"] == "rack"
    assert client.post("/api/advice-live", json=body, headers=headers).status_code == 403
    body["consent"] = True
    assert client.post("/api/advice-live", json=body).status_code == 401
    result = client.post("/api/advice-live", json=body, headers=headers).json()
    assert result["findings"][0]["topic"] == "cost" and len(calls) == 1
    assert all(v not in calls[0] for v in ("Meridian", "Tampines", "10.42.", "GigabitEthernet"))


def test_team_and_history(tmp_path, doc, monkeypatch):
    monkeypatch.setenv("NA_TEAM", "1")
    with TestClient(server.create_app(tmp_path / "team.db")) as c:
        assert c.get("/api/start").json()["team"]
        assert c.get("/classic/health").status_code == 404
        assert c.get("/workspace/availability").status_code == 404
        assert c.post("/api/preview", json=doc.model_dump()).status_code == 401
        a, b = identity(c, "engineer", "engineer"), identity(c, "reviewer", "reviewer")
        body = dict(previous=0, project=doc.model_dump())
        assert c.post("/api/projects", json=body, headers=b).status_code == 403
        assert c.post("/api/projects", json=body, headers=a).status_code == 201
        path = "/api/projects/1/1/"
        note = dict(text="Check the cabling design.")
        r = c.post(path + "comments", json=note, headers=b).json()
        assert r["status"] == "DRAFT" and r["events"][-1]["actor"] == "reviewer"
        assert (
            c.post(path + "decision", json=dict(action="trial", note=note["text"]), headers=a).status_code
            == 422
        )
        body.update(project_id=1, previous=1)
        body["project"]["sites"][0]["growth"] = 40
        assert c.post("/api/projects", json=body, headers=a).status_code == 201
        assert c.post(path + "comments", json=note, headers=b).status_code == 409
        delta = c.get("/api/projects/1/2/changes", headers=b).json()
        assert dict(metric="forecast", previous=178, current=188) in delta
        assert c.post("/api/logout", json={}, headers=a).status_code == 200
        assert c.post("/api/preview", json=doc.model_dump(), headers=a).status_code == 401
