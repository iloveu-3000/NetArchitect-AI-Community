"""Loopback office planner with optional authenticated team mode."""

import json
import os
from base64 import b64encode
from contextlib import asynccontextmanager
from pathlib import Path
from threading import BoundedSemaphore, Lock

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from designer import records
from designer.models import Catalog
from enterprise import (
    __version__,
    advisor,
    catalogue,
    feed,
    field,
    members,
    pilot,
    procurement,
    radio,
    scenarios,
    supply,
    team,
)
from enterprise.access import credentials, invoke, login, logout
from enterprise.coach import Question, explain
from enterprise.delivery import customer_file
from enterprise.handover import handover
from enterprise.intake import EXAMPLE, RESOLVERS, Spreadsheet, extract, from_csv, gem
from enterprise.inventory import SAMPLES, Snapshot, compare
from enterprise.models import Project, RequestText, Review, Revision
from enterprise.planning import CATALOG, plan_project
from enterprise.storage import connect
from planner import control

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "frontend" / "dist"
CLOUD = Lock()
FEED = Lock()


def compute(doc):
    try:
        return plan_project(doc)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


def decide(db, user, pid, number, payload):
    record = records.read(db, pid, number)
    name = user["name"]
    action, state, note = payload.action, record["status"], payload.note

    def change(to, **kwargs):
        return records.transition(db, record, name, to, note, **kwargs)

    if action in ("submit", "approve"):
        proposed = compute(Project.model_validate(record["payload"]))
        if (
            not record["payload"].get("acknowledged")
            or proposed["errors"]
            or json.loads(json.dumps(proposed)) != record["output"]
        ):
            raise control.Rule(409, "Resolve blocking findings or refresh this design in a new revision.")
    if action == "submit":
        control.require(user, "engineer")
        if state == "DRAFT":
            return change("IN REVIEW", author=name)
    if action == "withdraw" and name == record["author"] and state == "IN REVIEW":
        return change("RETURNED")
    if action in ("approve", "return"):
        control.require(user, "reviewer")
        if name == record["author"]:
            raise control.Rule(403, "Ask a separate reviewer.")
        if state == "IN REVIEW":
            return change("APPROVED" if action == "approve" else "RETURNED", reviewer=name)
    raise control.Rule(409, "This action does not match the current revision or its status.")


def create_app(file=None, web=WEB):
    restricted = False
    team_only = os.getenv("NA_TEAM") == "1"
    planning_slots = BoundedSemaphore(4)
    signin_slots = BoundedSemaphore(2)
    port = os.getenv("NA_PORT", "8060")

    @asynccontextmanager
    async def life(app):
        nonlocal restricted, team_only
        engine = connect(file)
        restricted = members.activate(engine, os.getenv("NA_PROJECT_ACL") == "1")
        team_only = restricted or team_only
        app.state.control_engine = engine
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(
        title="NetArchitect AI Community", lifespan=life, docs_url=None, redoc_url=None, openapi_url=None
    )
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"] + (["testserver"] if file else [])
    )
    app.post("/api/login")(login)
    app.post("/api/logout")(logout)

    @app.middleware("http")
    async def local(request: Request, call_next):
        if team_only:
            path = request.url.path
            if not (
                path in ("/", "/health", "/mark.svg", "/inventory.csv")
                or path.startswith(("/assets/", "/api/"))
            ):
                return JSONResponse({"detail": "Only the team designer is available."}, 404)
            if path.startswith("/api/") and path not in ("/api/start", "/api/login"):
                auth = request.headers.get("authorization", "").split()
                if len(auth) != 2 or auth[0].lower() != "bearer":
                    return JSONResponse({"detail": "Sign in to the team workspace first."}, 401)
                try:
                    control.identify(app.state.control_engine, auth[1])
                except control.Rule:
                    return JSONResponse({"detail": "Sign in again."}, 401)
        if request.method in {"POST", "PATCH", "DELETE"}:
            if request.headers.get("origin") not in (
                None,
                f"http://127.0.0.1:{port}",
                f"http://localhost:{port}",
            ):
                return JSONResponse({"detail": f"Open the local designer on port {port}."}, 403)
            size = request.headers.get("content-length", "0" if request.method == "DELETE" else "")
            if not size.isdigit() or len(size) > 7 or int(size) > 1000000:
                return JSONResponse({"detail": "Request too large."}, 413)
            if (
                request.method != "DELETE"
                and request.headers.get("content-type", "").split(";")[0] != "application/json"
            ):
                return JSONResponse({"detail": "Expected JSON."}, 415)
        gate = (
            signin_slots
            if request.url.path == "/api/login"
            else planning_slots
            if request.method == "POST"
            else None
        )
        if gate and not gate.acquire(blocking=False):
            return JSONResponse(
                {"detail": "The local planner is busy. Try again shortly."},
                429,
                headers={"Retry-After": "2", "Cache-Control": "no-store"},
            )
        try:
            response = await call_next(request)
        finally:
            if gate:
                gate.release()
        response.headers.update(
            {
                "Referrer-Policy": "no-referrer",
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Cross-Origin-Resource-Policy": "same-origin",
                "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
                "Content-Security-Policy": "default-src 'self'; "
                "img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
            }
        )
        return response

    @app.get("/health")
    def health():
        return {"service": "netarchitect-community", "version": __version__}

    @app.exception_handler(RequestValidationError)
    async def bad_data(request, error):
        # Never reflect entire credentials or briefs back in validation errors.
        first = error.errors()[0]
        path = " › ".join(str(k + 1) if isinstance(k, int) else k for k in first["loc"][1:])
        return JSONResponse({"detail": (path + " · " if path else "") + first["msg"]}, 422)

    @app.get("/api/start")
    def start():
        return dict(
            version=__version__,
            team=team_only,
            restricted=restricted,
            models=catalogue.INVENTORY,
            equipment=catalogue.Equipment(),
            profiles=supply.PROFILES,
            supplier=feed.enabled(),
            columns=supply.HEADER,
            example=EXAMPLE,
            prices=Catalog(),
            catalog=CATALOG,
            samples=SAMPLES,
            resolvers=RESOLVERS,
            cloud=bool(os.getenv("GEMINI_API_KEY", "").strip()) and os.getenv("NA_ENABLE_GEMINI") == "1",
            storage=app.state.control_engine.dialect.name,
        )

    @app.get("/api/scenarios/{number}")
    def scenario(number: int):
        return invoke(scenarios.build, number)

    @app.post("/api/import")
    def import_inventory(body: Spreadsheet):
        return invoke(from_csv, body.text)

    @app.post("/api/quote")
    def quote(sheet: supply.Sheet):
        return invoke(supply.read_quote, sheet)

    @app.post("/api/quote-live")
    def live_quote(doc: feed.Refresh, user=Depends(credentials)):
        invoke(control.require, user, "engineer")
        if not doc.consent or not feed.enabled():
            raise HTTPException(403, "Configure a supplier and confirm this refresh.")
        if not FEED.acquire(blocking=False):
            raise HTTPException(429, "A supplier request is already running.")
        try:
            return invoke(feed.refresh, doc.code)
        except feed.FeedError as exc:
            raise HTTPException(502, str(exc)) from None
        finally:
            FEED.release()

    @app.post("/api/read")
    def read_brief(doc: RequestText):
        return invoke(extract, doc.text)

    @app.post("/api/gemini")
    def assistant(doc: RequestText, user=Depends(credentials)):
        invoke(control.require, user, "engineer")
        if not doc.consent or not start()["cloud"]:
            raise HTTPException(403, "Enable Gemini locally and confirm this specific request.")
        if not CLOUD.acquire(blocking=False):
            raise HTTPException(429, "One model request is in progress.")
        try:
            return invoke(extract, doc.text, True)
        except gem.ProviderError as error:
            raise HTTPException(502, str(error)) from None
        finally:
            CLOUD.release()

    @app.post("/api/preview")
    def preview(doc: Project):
        if not doc.acknowledged:
            raise HTTPException(422, "Review the extracted quantities and assumptions first.")
        return compute(doc)

    @app.post("/api/ask")
    def ask(query: Question):
        return {"answer": invoke(explain, query)}

    @app.post("/api/advice")
    def advice(query: advisor.Advisory):
        return invoke(advisor.advise, query)

    @app.post("/api/advice-live")
    def live_advice(query: advisor.Advisory, user=Depends(credentials)):
        invoke(control.require, user, "engineer")
        if not query.consent or not start()["cloud"]:
            raise HTTPException(403, "Enable Gemini and confirm this specific request.")
        if not CLOUD.acquire(blocking=False):
            raise HTTPException(429, "A request is already running.")
        try:
            return invoke(advisor.advise, query, True)
        except gem.ProviderError as error:
            raise HTTPException(502, str(error)) from None
        finally:
            CLOUD.release()

    @app.post("/api/tenders")
    def tenders(body: procurement.Compare):
        return invoke(procurement.compare, body, preview(body.project))

    @app.post("/api/alternatives")
    def alternatives(query: radio.Study):
        return invoke(advisor.alternatives, query)

    @app.post("/api/placement")
    def placement(query: radio.Study):
        if query.site > len(query.project.sites):
            raise HTTPException(422, "Choose an existing site.")
        plan = preview(query.project)
        return invoke(radio.study, plan["sites"][query.site - 1], query.project.sites[query.site - 1])

    @app.post("/api/field")
    def field_check(submission: field.Submission):
        return invoke(field.evaluate, submission.project, preview(submission.project), submission.text)

    @app.post("/api/compare")
    def compare_snapshot(doc: Snapshot):
        if doc.site > len(doc.project.sites):
            raise HTTPException(422, "Select a valid project site.")
        site = preview(doc.project)["sites"][doc.site - 1]
        return invoke(compare, site, doc.os, doc.text, doc.role)

    def allowed(pid, user):
        if restricted:
            invoke(members.authorize, app.state.control_engine, pid, user["name"])

    @app.get("/api/projects")
    def projects(user=Depends(credentials)):
        return records.listing(app.state.control_engine, actor=user["name"] if restricted else None)

    @app.post("/api/projects", status_code=201)
    def save(payload: Revision, user=Depends(credentials)):
        invoke(control.require, user, "engineer")
        if payload.project_id is not None:
            allowed(payload.project_id, user)
        return invoke(
            records.save,
            app.state.control_engine,
            payload,
            preview(payload.project),
            user["name"],
            restricted,
        )

    @app.get("/api/projects/{pid}/{number}")
    def read(pid: int, number: int, user=Depends(credentials)):
        allowed(pid, user)
        return invoke(records.read, app.state.control_engine, pid, number)

    @app.post("/api/projects/{pid}/{number}/pilot")
    def check_pilot(pid: int, number: int, payload: pilot.Submission, user=Depends(credentials)):
        record = read(pid, number, user)
        return invoke(pilot.inspect_revision, record, payload)

    @app.post("/api/projects/{pid}/{number}/comments")
    def comment(pid: int, number: int, payload: team.Comment, user=Depends(credentials)):
        allowed(pid, user)
        return invoke(team.comment, app.state.control_engine, user, pid, number, payload)

    @app.get("/api/projects/{pid}/{number}/changes")
    def changes(pid: int, number: int, user=Depends(credentials)):
        if number < 2:
            raise HTTPException(422, "Select revision 2 or later.")
        return team.compare(read(pid, number, user), read(pid, number - 1, user))

    @app.post("/api/projects/{pid}/{number}/decision")
    def action(pid: int, number: int, payload: Review, user=Depends(credentials)):
        allowed(pid, user)
        return invoke(decide, app.state.control_engine, user, pid, number, payload)

    def pack(item, customer=False):
        if customer and item["output"]["errors"]:
            raise HTTPException(409, "Clear blocking checks before preparing a customer proposal.")
        if customer:
            data = customer_file(item)
            return {
                "name": f"Proposal-P{item['project_id']}-R{item['number']}.zip",
                "size": len(data),
                "archive": b64encode(data).decode("ascii"),
            }
        data = handover(item)
        return {
            "name": f"NetArchitect-P{item['project_id']}-R{item['number']}.zip",
            "size": len(data),
            "archive": b64encode(data).decode("ascii"),
        }

    @app.get("/api/projects/{pid}/{number}/export")
    def export(pid: int, number: int, customer: bool = False, user=Depends(credentials)):
        record = read(pid, number, user)
        if customer:
            if record["output"].get("planner_version") != __version__:
                raise HTTPException(
                    409, "Recalculate this historical plan as a new revision before issuing a proposal."
                )
            if any(row["number"] > number for row in record["history"]):
                raise HTTPException(409, "Open the latest revision before issuing a proposal.")
            refreshed = compute(Project.model_validate(record["payload"]))
            if refreshed["errors"] or json.loads(json.dumps(refreshed)) != record["output"]:
                raise HTTPException(409, "Recheck this revision and the supplier expiry before export.")
        return pack(record, customer)

    @app.post("/api/draft")
    def draft(doc: Project, customer: bool = False):
        return pack(
            dict(
                project_id=0,
                number=0,
                status="UNSAVED DRAFT",
                payload=doc.model_dump(),
                output=preview(doc),
                events=[],
            ),
            customer,
        )

    @app.get("/inventory.csv")
    def template():
        return FileResponse(ROOT / "examples" / "office-inventory.csv", filename="office-inventory.csv")

    @app.get("/")
    def root():
        return (
            FileResponse(web / "index.html")
            if (web / "index.html").is_file()
            else HTMLResponse("Build the frontend first. See README.md.", 503)
        )

    if (web / "assets").exists():
        app.mount("/assets", StaticFiles(directory=web / "assets"), name="assets")
        app.get("/mark.svg")(lambda: FileResponse(web / "mark.svg"))
    return app


if __name__ == "__main__":
    uvicorn.run(create_app(), host="127.0.0.1", port=int(os.getenv("NA_PORT", "8060")), access_log=False)
