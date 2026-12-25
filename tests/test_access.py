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
