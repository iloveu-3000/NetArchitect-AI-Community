"""Check this installation using a temporary, fictional project and a recovery rehearsal."""

import argparse
import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from designer import records
from enterprise import __version__, backup, field, members, storage
from enterprise.delivery import customer_file
from enterprise.handover import handover
from enterprise.models import Project, Revision
from enterprise.planning import plan_project

ROOT = Path(__file__).resolve().parents[1]


def verify(check, message):
    if not check:
        raise ValueError(message)


def check_installation(web=False):
    passed = []
    if web:
        base = ROOT / "frontend" / "dist"
        verify(
            (base / "index.html").is_file()
            and any((base / "assets").glob("*.js"))
            and any((base / "assets").glob("*.css")),
            "Build the dashboard with npm or rebuild the Compose service.",
        )
        passed.append("dashboard files")
    doc = Project.model_validate_json((ROOT / "examples" / "campus.json").read_bytes())
    doc.acknowledged = True
    plan = plan_project(doc)
    summary = plan["summary"]
    verify(
        not plan["errors"] and all(row["passed"] for row in plan["audit"]),
        "Resolve failed checks in the bundled campus plan.",
    )
    verify(
        [summary[k] for k in ("devices", "forecast", "switches", "aps")] == [204, 258, 10, 6],
        "Unexpected campus quantities.",
    )
    passed.append("two-site plan and equipment counts")
    cases = plan["sites"][0]["fabric"]["cases"]
    verify(
        any(
            c["kind"] == "Device" and c["key"] == "C1" and not c["unreachable"] and not c["split"]
            for c in cases
        ),
        "Core failure scenario differs from the example.",
    )
    passed.append("alternate physical path")
    with TemporaryDirectory() as directory:
        db, key, archive, restored = [
            Path(directory) / file
            for file in ("test.sqlite3", "test.key", "snapshot.nab", "copy.sqlite3")
        ]
        engine = storage.connect(db)
        try:
            members.activate(engine, True)
            draft = records.save(engine, Revision(project=doc, previous=0), plan, "fixture", True)
            verify(
                not records.listing(engine, actor="unassigned"),
                "Unexpected access to a restricted revision.",
            )
            passed.append("project isolation")
            with ZipFile(BytesIO(handover(draft))) as package:
                verify(
                    package.testzip() is None
                    and {
                        "field-evidence.json",
                        "supplier-request.csv",
                        "interconnects.csv",
                        "project.json",
                        "engineering.xlsx",
                        "design-review.pdf",
                        "virtual-validation.json",
                    }
                    <= set(package.namelist()),
                    "Check engineering ZIP contents.",
                )
                form = package.read("field-evidence.json").decode()
                verify(
                    field.evaluate(doc, plan, form)["status"] == "Follow up",
                    "Unfilled evidence was accepted.",
                )
            with ZipFile(BytesIO(customer_file(draft))) as proposal:
                verify(
                    proposal.testzip() is None and proposal.namelist() == ["proposal.html"],
                    "Unexpected customer proposal contents.",
                )
            passed.extend(["engineering and customer archives", "incomplete field evidence rejected"])
            backup.keyfile(key)
            backup.snapshot(db, archive, key)
        finally:
            engine.dispose()
        backup.restore(archive, restored, key)
        recovered = storage.connect(restored)
        try:
            verify(
                members.activate(recovered)
                and len(records.listing(recovered, actor="fixture")) == 1
                and not records.listing(recovered, actor="unassigned")
                and records.read(recovered, 1, 1) == draft,
                "Recovered revision or assignments differ.",
            )
        finally:
            recovered.dispose()
        passed.append("encrypted snapshot and recovery")
    return dict(
        version=__version__,
        status="passed",
        checks=passed,
        scope="Fictional data only. Confirm physical equipment and customer evidence separately.",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", action="store_true", help="Also require built dashboard files.")
    args = parser.parse_args()
    try:
        report = check_installation(args.web)
    except Exception as exc:
        print(json.dumps(dict(version=__version__, status="failed", reason=str(exc)), indent=2))
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
