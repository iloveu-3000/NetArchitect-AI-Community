"""Operator controls, tested on disposable databases only."""

import json
import secrets
import time
from pathlib import Path

import pyotp
import pytest
from fastapi.testclient import TestClient

from designer import records
from enterprise import backup, members, mfa, server, storage
from planner import control


def identity(c, name, role="engineer"):
    secret = secrets.token_urlsafe(24)
    control.register(c.app.state.control_engine, name, role, secret)
    body = c.post("/api/login", json=dict(name=name, password=secret)).json()
    return {"Authorization": "Bearer " + body["token"]}


def project():
    data = json.loads(Path("examples/campus.json").read_bytes())
    data["acknowledged"] = True
    return dict(previous=0, project=data)


def test_restricted(tmp_path, monkeypatch):
    path = tmp_path / "team.db"
    monkeypatch.setenv("NA_PROJECT_ACL", "1")
    with TestClient(server.create_app(path)) as c:
        engine = c.app.state.control_engine
        a, b, r = identity(c, "alice"), identity(c, "bob"), identity(c, "reader", "reviewer")
        body = project()
        assert c.post("/api/projects", headers=a, json=body).status_code == 201
        body.update(project_id=1, previous=1)
        assert c.post("/api/projects", headers=b, json=body).status_code == 404
        assert c.post("/api/projects", headers=a, json=body).status_code == 201
        url = "/api/projects/1/2"
        for user in (b, r):
            assert c.post(url + "/pilot", headers=user, json={"text": "{}"}).status_code == 404
            assert c.get("/api/projects", headers=user).json() == []
            for route in ("", "/export", "/export?customer=true", "/changes"):
                assert c.get(url + route, headers=user).status_code == 404
            assert (
                c.post(url + "/comments", headers=user, json=dict(text="Access test")).status_code == 404
            )
            assert (
                c.post(
                    url + "/decision",
                    headers=user,
                    json=dict(action="approve", note="Reviewed in the test"),
                ).status_code
                == 404
            )
        with pytest.raises(ValueError, match="engineer"):
            members.manage(engine, "revoke", 1, "alice")
        assert len(c.get("/api/projects", headers=a).json()) == 1
        members.manage(engine, "grant", 1, "reader")
        assert c.get(url + "/changes", headers=r).status_code == 200
        members.manage(engine, "revoke", 1, "reader")
        assert c.get(url, headers=r).status_code == 404
    monkeypatch.delenv("NA_PROJECT_ACL")
    with TestClient(server.create_app(path)) as c:
        assert c.get("/api/start").json()["restricted"]
        assert c.post("/api/preview", json=body["project"]).status_code == 401
        assert c.get(url, headers=a).status_code == 200
        assert c.get(url, headers=b).status_code == 404


def test_existing_library(tmp_path):
    with TestClient(server.create_app(tmp_path / "team.db")) as c:
        engine = c.app.state.control_engine
        a = identity(c, "operator1")
        assert c.post("/api/projects", headers=a, json=project()).status_code == 201
        assert members.activate(engine, True)
        assert c.get("/api/projects", headers=a).status_code == 401
        assert not records.listing(engine, actor="operator1")
        members.manage(engine, "grant", 1, "operator1")
        assert records.listing(engine, actor="operator1")


def test_factor(tmp_path, monkeypatch):
    start = int(time.time())
    with TestClient(server.create_app(tmp_path / "test.db")) as c:
        db = c.app.state.control_engine
        name = "alice"
        args = dict(name=name, password=secrets.token_urlsafe(22))
        control.register(db, name, "engineer", args["password"])

        def signin(code=""):
            return c.post("/api/login", json=dict(**args, code=code))

        first = signin().json()["token"]
        seed = pyotp.random_base32()
        otp = pyotp.TOTP(seed)
        monkeypatch.setattr(time, "time", lambda: start)
        with pytest.raises(ValueError):
            mfa.set_factor(db, name, seed, "bad")
        mfa.set_factor(db, name, seed, otp.at(start))
        with pytest.raises(control.Rule):
            control.identify(db, first)
        assert signin().status_code == 401
        assert signin(otp.at(start)).status_code == 401
        monkeypatch.setattr(time, "time", lambda: start + 30)
        assert signin(otp.at(start + 30)).status_code == 200
        assert signin(otp.at(start + 30)).status_code == 401
        assert signin(123).status_code == 400
        mfa.set_factor(db, name)
        assert signin().status_code == 200


def test_snapshot(tmp_path, monkeypatch):
    db, key, other, file, out = [
        tmp_path / n for n in ("source.db", "one.key", "two.key", "copy.nab", "restored.db")
    ]
    backup.keyfile(key)
    backup.keyfile(other)
    monkeypatch.setenv("NA_PROJECT_ACL", "1")
    with TestClient(server.create_app(db)) as c:
        a = identity(c, "alice")
        assert c.post("/api/projects", headers=a, json=project()).status_code == 201
        backup.snapshot(db, file, key)
        assert b"Meridian" not in file.read_bytes()
        assert c.get("/api/projects", headers=a).status_code == 200
        with pytest.raises(FileExistsError):
            backup.snapshot(db, file, key)
        with pytest.raises(ValueError, match="Wrong key"):
            backup.restore(file, out, other)
        assert not out.exists()
        backup.restore(file, out, key)
        with pytest.raises(FileExistsError):
            backup.restore(file, db, key)
        file.write_bytes(file.read_bytes()[:-10])
        with pytest.raises(ValueError, match="damaged"):
            backup.restore(file, tmp_path / "bad.db", key)
    db2 = storage.connect(out)
    try:
        assert members.activate(db2)
        assert records.listing(db2, actor="alice")[0]["customer"] == "Meridian Freight"
        assert not records.listing(db2, actor="bob")
        with pytest.raises(control.Rule):
            control.identify(db2, a["Authorization"].split()[1])
    finally:
        db2.dispose()


def test_complete_pilot_with_synthetic_records(tmp_path):
    import csv
    from datetime import date, timedelta
    from io import StringIO
    from math import log10

    from enterprise import field, procurement
    from enterprise.models import Project

    with TestClient(server.create_app(tmp_path / "pilot.db")) as c:
        a, r = identity(c, "author"), identity(c, "checker", "reviewer")
        body = project()
        saved = c.post("/api/projects", headers=a, json=body).json()
        plan = saved["output"]
        url = "/api/projects/1/1"
        doc = Project.model_validate(saved["payload"])
        form = field.evaluate(doc, plan)
        assert len(form["hardware"]) == 8
        assert len(form["switches"]) == 6
        for switch in form["switches"]:
            site = plan["sites"][int(switch["device"].split("-")[0][1:]) - 1]
            switch.update(
                model=site["hardware"]["model"],
                firmware="fixture",
                access_ports=48,
                uplinks=2,
                available_poe_w=740,
            )
        for g in form["hardware"]:
            g.update(observed_model=g["expected_model"], observed_count=g["required"], firmware="fixture")
        for site, office in zip(plan["sites"], doc.sites, strict=True):
            rf = office.physical
            for ap in site["floor"]:
                level = rf.eirp - (32.45 + 20 * log10(float(rf.band)))
                form["readings"].append(
                    dict(site=site["index"], x=ap["x"], y=ap["y"], strongest_dbm=level)
                )
        today = date.today()
        form.update(
            tests=dict.fromkeys(form["tests"], "pass"),
            customer="accepted",
            measured_on=today.isoformat(),
            witness_ref="fixture",
            feedback="Synthetic observations",
        )

        def quote(price=10, days=7, available=999):
            out = StringIO()
            w = csv.writer(out)
            w.writerow(procurement.HEADER)
            for item, count in procurement.required(plan).items():
                w.writerow(
                    [
                        "Fixture",
                        "Offer",
                        today - timedelta(days=3),
                        today + timedelta(days=days),
                        "SGD",
                        1,
                        0,
                        item,
                        count,
                        price,
                        available,
                    ]
                )
            return out.getvalue()

        def check(sheet=""):
            return c.post(url + "/pilot", headers=r, json=dict(text=json.dumps(form), quote=sheet))

        initial = check().json()
        assert not initial["independently_approved"] and not initial["offer"]
        for user, action in [(a, "submit"), (r, "approve")]:
            assert (
                c.post(
                    url + "/decision", headers=user, json=dict(action=action, note="Synthetic check only")
                ).status_code
                == 200
            )
        result = check(quote()).json()
        assert result["issues"] == []
        assert result["current"] and result["independently_approved"] and result["calculation_matches"]
        assert result["status"] == "Evidence ready for independent verification"
        assert "Fixture" not in json.dumps(result)
        assert check(quote(days=-1)).status_code == 422
        assert check(quote(available=0)).json()["offer"]["shortages"]
        assert "budget" in check(quote(price=50000)).json()["issues"][0]
        group = form["hardware"][0]
        group["observed_count"] = 0
        assert group["group"] in check(quote()).json()["issues"][0]
        group["observed_count"] = group["required"]
        group["required"] += 1
        assert check().status_code == 422
        group["required"] -= 1
        assert (
            c.post("/api/projects", headers=a, json={**body, "previous": 1, "project_id": 1}).status_code
            == 201
        )
        old = check(quote()).json()
        assert not old["current"] and old["status"] == "Follow up"


def test_preserve_history_and_refresh_proposals(tmp_path):
    from enterprise.models import Revision
    from enterprise.planning import plan_project

    with TestClient(server.create_app(tmp_path / "historical.db")) as c:
        actor = identity(c, "author")
        rev = Revision.model_validate(project())
        output = plan_project(rev.project)
        output.pop("planner_version")
        records.save(c.app.state.control_engine, rev, output, "author")
        path = "/api/projects/1/"

        def proposal(n):
            return c.get(path + str(n) + "/export?customer=true", headers=actor)

        assert c.get(path + "1/export", headers=actor).status_code == 200
        assert proposal(1).status_code == 409
        for previous in (1, 2):
            assert (
                c.post(
                    "/api/projects",
                    headers=actor,
                    json={**project(), "previous": previous, "project_id": 1},
                ).status_code
                == 201
            )
            assert proposal(previous + 1).status_code == 200
        assert proposal(2).status_code == 409
        assert "planner_version" not in c.get(path + "1", headers=actor).json()["output"]


def test_controls(tmp_path):
    with TestClient(server.create_app(tmp_path / "gate.db")) as c:
        res = c.get("/api/start")
        assert res.headers["cache-control"] == "no-store" and res.headers["x-frame-options"] == "DENY"
        assert "frame-ancestors 'none'" in res.headers["content-security-policy"]
        assert (
            c.post(
                "/api/preview", content=b"x" * 1000001, headers={"Content-Type": "application/json"}
            ).status_code
            == 413
        )
        assert (
            c.post("/api/preview", content="{}", headers={"Content-Type": "text/plain"}).status_code
            == 415
        )
        payload = {"name": "fixture", "password": secrets.token_urlsafe(26)}
        for _ in range(5):
            resp = c.post("/api/login", json=payload)
            assert resp.status_code == 401 and payload["password"] not in resp.text
        assert c.post("/api/login", json=payload).status_code == 429
        assert c.post("/api/login", json={**payload, "role": "engineer"}).status_code == 400
