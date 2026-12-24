"""The public workflow, from an untrusted inventory to a private handover."""

import json
from datetime import date, timedelta
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from enterprise import cli, intake, planning, server
from enterprise.models import Project

ROOT = Path(__file__).resolve().parents[1]
CSV = (ROOT / "examples/office-inventory.csv").read_text(encoding="utf8")


def sample():
    return Project(**json.loads((ROOT / "examples/meridian-studio.json").read_text(encoding="utf8")))


def test_reconcile_forecast():
    doc = sample()
    plan = planning.plan_project(doc)
    assert plan["summary"]["forecast"] == 178
    assert not plan["errors"] and all(c["passed"] for c in plan["audit"])
    sales = next(a for a in plan["sites"][0]["allocations"] if a["department"] == "Sales")
    assert sales["planned_devices"] == 32 + 32 + 3 and sales["required_ips"] == 68
    assert sales["dhcp"]["dynamic_clients"] == 64
    assert sales["dhcp"]["fixed_printers"] == ("10.42.0.2", "10.42.0.4")
    assert sales["dhcp"]["dhcp_start"] == "10.42.0.5"


def test_rounding_changes_prefix():
    doc = sample()
    # With one endpoint in each of four groups, 25% growth must allocate eight.
    sales = doc.sites[0].departments[0]
    from designer.models import Item

    sales.items = [Item(name=f"Group {i}", kind="wired", count=1) for i in range(4)]
    plan = planning.plan_project(doc)
    row = next(r for r in plan["sites"][0]["allocations"] if r["department"] == sales.name)
    assert (row["planned_devices"], row["prefix"]) == (8, 28)


def test_internal_resolver_and_reserved_vlans():
    doc = sample()
    doc.dns = ["10.42.0.1", "10.42.2.5"]
    doc.sites[1].avoid_vlans = [110, 120]
    doc.sites[1].departments[0].vlan = None
    plan = planning.plan_project(doc)
    assert not plan["errors"]
    for ip in map(IPv4Address, doc.dns):
        for site in plan["sites"]:
            assert all(ip not in IPv4Network(a["subnet"]) for a in site["allocations"])
        assert all(ip not in IPv4Network(link["cidr"]) for link in plan["links"])
    assert not {110, 120}.intersection(a["vlan"] for a in plan["sites"][1]["allocations"])


@pytest.mark.parametrize(
    "before,after",
    [
        ("wireless,25", "wired,0"),
        ("phone,25,7", "phone,25,0"),
        ("Printers,printer", "Laptops,printer"),
        ("IP phones,phone,25,7,120", "IP phones,phone,25,7,125"),
        ("Laptops,wireless", "Laptops,unknown"),
        ("Tampines HQ,Sales,Laptops", "Tampines HQ,Sales,=x"),
        ("0,120,no,25,300", "0,120,no,35,300"),
    ],
)
def test_row_errors(before, after):
    with pytest.raises(ValueError, match="Row"):
        intake.from_csv(CSV.replace(before, after, 1))


def test_api_csv_requires_dns_and_protects_errors(tmp_path):
    with TestClient(server.create_app(tmp_path / "test.db")) as c:
        r = c.post("/api/import", json={"text": CSV})
        assert r.status_code == 200
        draft = dict(
            r.json()["draft"], customer="North", name="Pilot", block="10.40.0.0/16", acknowledged=True
        )
        assert c.post("/api/draft?customer=true", json=draft).status_code == 409
        result = c.post("/api/preview", json=draft).json()
        assert any("DNS" in e for e in result["errors"])
        draft["dns"] = ["10.40.255.1"]
        assert not c.post("/api/preview", json=draft).json()["errors"]
        assert (
            c.post("/api/preview", json=draft, headers={"Origin": "https://example.com"}).status_code
            == 403
        )
        assert c.get("/api/projects").status_code == 401
        assert c.get("/inventory.csv").status_code == 200


def test_csv_command(tmp_path):
    out = tmp_path / "project"
    flags = [
        str(ROOT / "examples/office-inventory.csv"),
        "--name",
        "Pilot",
        "--company",
        "Office",
        "--block",
        "10.40.0.0/16",
        "--dns",
        "10.40.200.1",
        "--out",
        str(out),
    ]
    with pytest.raises(SystemExit):
        cli.main(flags)
    assert not out.exists()
    assert cli.main(flags + ["--reviewed"]) == 0
    with ZipFile(out / "engineering.zip") as z:
        assert z.testzip() is None
        assert {"design-checks.csv", "reservations.csv", "project.json", "addresses.csv"} <= set(
            z.namelist()
        )
    with ZipFile(out / "proposal.zip") as z:
        assert z.namelist() == ["proposal.html"]
        assert b"10.40." not in z.read("proposal.html")
    with pytest.raises(SystemExit):
        cli.main(flags + ["--reviewed"])


def test_real_quote_prices_but_no_internal_metadata():
    from enterprise.delivery import proposal
    from enterprise.supply import HEADER, Sheet, read_quote

    today = date.today().isoformat()
    end = (date.today() + timedelta(days=10)).isoformat()
    parts = [
        ("switch24", "C9200L-24P-4G"),
        ("switch48", "C9200L-48P-4G"),
        ("router500", "A500"),
        ("router1000", "A1000"),
        ("ap", "WAP1"),
    ]
    lines = [",".join(HEADER)] + [
        f"Internal Supply,PrivateRef,{today},{end},SGD,{k},{sku},99.99" for k, sku in parts
    ]
    result = read_quote(Sheet(code="4G", text="\n".join(lines)))
    doc = sample()
    doc.offer = result["offer"]
    doc.quote = "PrivateRef"
    doc.quoted_on = today
    doc.catalog = doc.catalog.model_copy(update=result["prices"])
    doc = Project.model_validate(doc.model_dump())
    plan = planning.plan_project(doc)
    body = proposal(dict(output=plan, payload=doc.model_dump(), number=0))
    assert "99.99" in body and "999.90" in body
    assert "Internal Supply" not in body and "PrivateRef" not in body


def test_incomplete_import_rejected_without_touching_files(tmp_path):
    path = tmp_path / "input.json"
    path.write_text('{"name":"Alpha","name":"Other"}', encoding="utf8")
    with pytest.raises(SystemExit):
        cli.main([str(path)])
