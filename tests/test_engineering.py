"""Reproducible checks with synthetic examples. No supplier, Gemini or device connections."""

import json
import secrets
from base64 import b64decode
from datetime import date
from io import BytesIO
from ipaddress import IPv4Network, IPv6Network
from math import log10
from pathlib import Path
from zipfile import ZipFile

import pytest
import yaml
from fastapi.testclient import TestClient
from pydantic import ValidationError

from enterprise import (
    advisor,
    audit,
    cli,
    feed,
    field,
    inventory,
    models,
    physical,
    planning,
    server,
    supply,
)
from planner import control
from planner import gemini_client as gem

EXAMPLE = Path("examples/paired-office.json")


@pytest.fixture
def doc():
    p = models.Project.model_validate_json(EXAMPLE.read_bytes())
    p.acknowledged = True
    return p


@pytest.fixture
def client(tmp_path):
    with TestClient(server.create_app(tmp_path / "review.db")) as app:
        yield app


def login(app, name):
    secret = secrets.token_urlsafe(18)
    control.register(app.app.state.control_engine, name, name, secret)
    token = app.post("/api/login", json=dict(name=name, password=secret)).json()["token"]
    return {"Authorization": "Bearer " + token}


def test_pair(doc):
    doc.backup = False
    initial = doc.model_dump()
    plan = planning.plan_project(doc)
    assert not plan["errors"] and doc.model_dump() == initial
    assert plan["summary"]["cost"] == 6740 and len(plan["audit"]) == 28
    assert [link["cost"] for link in plan["links"]] == [10, 100]
    for s in plan["sites"]:
        assert s["hardware"]["bom"][0]["qty"] == 2
        assert s["rack"]["items"][1].startswith("Edge R2")
        assert not any(IPv4Network(s["transit"]).overlaps(IPv4Network(n)) for n in plan["free"])
        idx = s["index"]
        configs = s["configs"]
        assert "ip dhcp pool" not in configs[f"S{idx}-R2.cfg"]
        assert "Tunnel101" not in configs[f"S{idx}-R1-OSPF-reference.cfg"]
        assert "Tunnel101" in configs[f"S{idx}-R2-OSPF-reference.cfg"]
        for row in s["allocations"]:
            n = IPv4Network(row["subnet"])
            assert row["gateway_count"] == 3
            assert row["edges"] == [str(n[2]), str(n[3])]
            if row["department"] == "Sales":
                assert row["dhcp"]["dhcp_start"] == "10.42.0.7"
                assert row["dhcp"]["fixed_printers"] == ("10.42.0.4", "10.42.0.6")
            if row["isolated"]:
                assert "Hold" in row["v6"]["use"]
        configs[f"S{idx}-R2.cfg"] = ""
    assert sum(not r["passed"] for r in audit.inspect(plan, doc)) == 2


def test_pair_constraints(doc):
    doc.budget = 6000
    doc.sites[0].physical.rack_u = 4
    plan = planning.plan_project(doc)
    assert any("budget" in s for s in plan["errors"])
    assert any("5U" in s for s in plan["errors"])
    doc.sites = doc.sites[:1]
    doc.ipv6 = "fd42:ace:5100::/56"
    doc.reserved6 = []
    doc.vendor = "Juniper"
    doc.series = "EX3400"
    s = planning.plan_project(doc)["sites"][0]
    assert "ge-0/2/1" in s["configs"]["S1-SW1.set"]
    assert "transit" not in s
    summary = "irb.120 up up inet 10.42.0.3/25"
    assert inventory.compare(s, "junos", summary, "R2")[0]["verdict"] == "Address up"
    assert inventory.compare(s, "junos", summary, "R1")[0]["verdict"] == "Missing"


@pytest.mark.parametrize(
    "parent,exclude",
    [
        ("", ["fd01::/64"]),
        ("ff00::/48", []),
        ("fe80::/64", []),
        ("2001:db8::1/48", []),
        ("fd00::/56", []),
        ("fd00::/48", ["fd00::/56", "fd00::/64"]),
        ("fd00::/48", ["fd01::/64"]),
        ("fd00::/48", ["fd00::/48"]),
        ("10.0.0.0/8", []),
        ("fd00::%eth0/48", []),
    ],
)
def test_blocked_prefixes(doc, parent, exclude):
    doc.ipv6 = parent
    doc.reserved6 = exclude
    with pytest.raises(ValueError, match="IPv6"):
        planning.plan_project(doc)


def test_ipv6_suballocations(doc):
    doc.ipv6 = "2001:db8::/32"
    doc.reserved6 = ["2001:db8::/33", "2001:db8:8000::/64"]
    plan = planning.plan_project(doc)
    assert plan["sites"][0]["ipv6"] == "2001:db8:8000:100::/56"
    assert any("Documentation" in w for w in plan["warnings"])
    for e in plan["links"]:
        n = IPv6Network(e["v6"]["prefix"])
        assert n.prefixlen == 127 and str(n[1]) == e["v6"]["r2"]
    assert len({s["cross6"]["prefix"] for s in plan["sites"]}) == 2
    plan["links"][0]["v6"] = plan["links"][1]["v6"]
    assert any(not c["passed"] for c in audit.inspect(plan, doc))


def test_radio(doc):
    office = doc.sites[0]
    office.physical.channels = [36, 40, 44]
    site = planning.plan_project(doc)["sites"][0]
    rf = site["rf"]
    assert rf["channels"] == [36, 40, 44]
    assert rf["sinr"][0][0] == pytest.approx(rf["cells"][0][0] - rf["noise"], abs=0.011)
    office.physical.channels = [36]
    crowded = planning.plan_project(doc)["sites"][0]["rf"]
    assert crowded["coverage"] == rf["coverage"] and crowded["usable"] < rf["usable"]
    office.physical.channels = [36, 36]
    with pytest.raises(ValidationError):
        models.Project.model_validate(doc.model_dump())


def test_catalogue(doc):
    assert len({p["sku"] for series in supply.PROFILES.values() for p in series["parts"]}) == 21
    doc.series = "DATA-4G"
    doc.sites = doc.sites[:1]
    site = doc.sites[0]
    site.length = site.width = 0
    site.physical = physical.Physical()
    site.departments = site.departments[:1]
    site.departments[0].items = site.departments[0].items[-1:]
    hw = planning.plan_project(doc)["sites"][0]["hardware"]
    assert hw["budget"] == 0 and hw["model"] == "C9200L-24T-4G"


def test_export_and_feedback(client, doc):
    draft = doc.model_dump()
    data = client.post("/api/draft", json=draft).json()
    with ZipFile(BytesIO(b64decode(data["archive"]))) as z:
        assert {
            "ipv6.csv",
            "channels.csv",
            "gateways.csv",
            "field-evidence.json",
            "drafts/S1-R2.cfg",
        } <= set(z.namelist())
        lab = yaml.safe_load(z.read("labs/S1/trunk.yaml"))
        assert len(lab["nodes"]) == 3 and len(lab["links"]) == 2
        assert "GigabitEthernet0/1" in lab["nodes"][1]["configuration"]
        template = json.loads(z.read("field-evidence.json"))
    assert client.post("/api/field", json={"project": draft}).json() == template
    incomplete = client.post("/api/field", json=dict(project=draft, text=json.dumps(template))).json()
    assert incomplete["status"] == "Follow up"
    plan = planning.plan_project(doc)
    for switch, s in zip(template["switches"], plan["sites"], strict=True):
        switch.update(
            model=s["hardware"]["model"],
            firmware="fixture",
            access_ports=48,
            uplinks=2,
            available_poe_w=740,
        )
        rules = doc.sites[s["index"] - 1].physical
        for ap in s["floor"]:
            level = rules.eirp - (32.45 + 20 * log10(float(rules.band)))
            template["readings"].append(dict(site=s["index"], x=ap["x"], y=ap["y"], strongest_dbm=level))
    template.update(
        measured_on=date.today().isoformat(),
        witness_ref="fixture",
        feedback="Synthetic observations",
        customer="accepted",
    )
    template["tests"] = dict.fromkeys(template["tests"], "pass")
    result = field.evaluate(doc, plan, json.dumps(template))
    assert not result["issues"] and result["wireless"][0]["mean_absolute_error_db"] == 0
    template["switches"][0]["available_poe_w"] = 1
    template["readings"][0]["strongest_dbm"] = -96
    template["customer"] = "changes requested"
    assert len(field.evaluate(doc, plan, json.dumps(template))["issues"]) == 3
    doc.sites[0].growth = 40
    with pytest.raises(ValueError, match="different plan"):
        field.evaluate(doc, planning.plan_project(doc), json.dumps(template))


def test_cli_review(tmp_path):
    out = tmp_path / "pilot"
    args = [str(EXAMPLE), "--reviewed"]
    assert cli.main(args + ["--out", str(out)]) == 0
    with ZipFile(out / "engineering.zip") as z:
        (out / "observed.json").write_bytes(z.read("field-evidence.json"))
    assert cli.main(args + ["--field", str(out / "observed.json")]) == 3


class Stub:
    status = 200
    body = b""

    def __init__(self, host, timeout):
        self.host = host

    def request(self, verb, path, headers, body=None):
        Stub.last = (self.host, verb, path, headers, body)

    def getresponse(self):
        return self

    def read(self, n):
        return self.body[:n]

    def close(self):
        pass


def test_supplier_access(client, monkeypatch):
    monkeypatch.setattr(feed, "HTTPSConnection", Stub)
    monkeypatch.setenv("NA_SUPPLIER_URL", "https://supplier.invalid/prices/")
    marker = secrets.token_hex(14)
    monkeypatch.setenv("NA_SUPPLIER_TOKEN", marker)
    today = date.today()
    text = (
        ",".join(supply.HEADER)
        + "\n"
        + "\n".join(
            f"Supplier,Ref,{today},{today},SGD,{key},{sku},790.99"
            for key, sku in zip(supply.SLOTS, ["C9200L-24P-4G", "C9200L-48P-4G", "EdgeA", "EdgeB", "AP"])
        )
    )
    monkeypatch.setattr(Stub, "body", text.encode())
    path = "/api/quote-live"
    engineer = login(client, "engineer")
    payload = dict(code="4G", consent=True)
    assert client.post(path, json=payload).status_code == 401
    assert client.post(path, json=payload, headers=login(client, "reviewer")).status_code == 403
    assert client.post(path, json=dict(code="4G"), headers=engineer).status_code == 403
    result = client.post(path, json=payload, headers=engineer)
    assert result.json()["prices"]["ap"] == 790.99 and marker not in result.text
    assert Stub.last[:3] == ("supplier.invalid", "GET", "/prices/4G.csv") and Stub.last[4] is None
    assert Stub.last[3]["Authorization"] == "Bearer " + marker
    assert client.post(path, json=dict(code="4X", consent=True), headers=engineer).status_code == 502
    monkeypatch.setattr(Stub, "status", 302)
    assert client.post(path, json=payload, headers=engineer).status_code == 502


@pytest.mark.parametrize(
    "url",
    [
        "http://supplier.invalid",
        "https://supplier.invalid?a=b",
        "https://operator@supplier.invalid",
        "https://supplier.invalid:8080/feed",
    ],
)
def test_feed_url(monkeypatch, url):
    monkeypatch.setenv("NA_SUPPLIER_URL", url)
    with pytest.raises(feed.FeedError):
        feed.refresh("4G")


def test_model_guards(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", secrets.token_hex(10))
    monkeypatch.setattr(gem, "HTTPSConnection", Stub)
    monkeypatch.setenv("NA_GEMINI_MODEL", "broken/path")
    with pytest.raises(gem.ProviderError, match="model ID"):
        gem.send_structured_request({}, advisor.Ranking)
    monkeypatch.setenv("NA_GEMINI_MODEL", "gemini-test")
    monkeypatch.setattr(Stub, "body", b" " * 262145)
    with pytest.raises(gem.ProviderError, match="size limit"):
        gem.send_structured_request({}, advisor.Ranking)
    assert Stub.last[2].endswith("gemini-test:generateContent")
    monkeypatch.setattr(Stub, "status", 503)
    with pytest.raises(gem.ProviderError, match="overloaded"):
        gem.send_structured_request({}, advisor.Ranking)


def test_relay_pair(doc):
    raw = doc.model_dump()
    raw["dhcp_servers"] = ["10.42.0.2", "10.42.0.3"]
    project = models.Project.model_validate(raw)
    plan = planning.plan_project(project)
    assert not plan["errors"]
    assert "10.42.0.2/32" in plan["protected"]
    for site in plan["sites"]:
        for role in (1, 2):
            body = site["configs"][f"S{site['index']}-R{role}.cfg"]
            assert "ip dhcp pool" not in body
            assert body.count("ip helper-address") == 2 * sum(not a["infra"] for a in site["allocations"])
    plan["sites"][0]["configs"]["S1-R2.cfg"] = plan["sites"][0]["configs"]["S1-R2.cfg"].replace(
        " ip helper-address 10.42.0.2", ""
    )
    assert any(not c["passed"] for c in audit.inspect(plan, project))


@pytest.mark.parametrize("values", [["10.0.0.1"], ["10.0.0.1", "10.0.0.1"], ["8.8.8.8", "10.0.0.1"]])
def test_invalid_relays(doc, values):
    with pytest.raises(ValidationError):
        models.Project.model_validate({**doc.model_dump(), "dhcp_servers": values})
