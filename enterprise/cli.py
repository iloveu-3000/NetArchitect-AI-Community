"""Use the same office planning engine from a terminal or a build job."""

import argparse
import json
from pathlib import Path

from pydantic import ValidationError

from enterprise.delivery import customer_file
from enterprise.handover import handover
from enterprise.intake import from_csv
from enterprise.models import Project
from enterprise.planning import plan_project
from planner.request import _unique_keys


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Project JSON or inventory CSV")
    parser.add_argument("--company")
    parser.add_argument("--name")
    parser.add_argument("--block")
    parser.add_argument(
        "--dns", action="append", help="Approved IPv4 resolver. Repeat for multiple servers."
    )
    parser.add_argument("--reserve", action="append", help="Additional occupied CIDR")
    parser.add_argument("--out", type=Path, help="New output folder for the two ZIPs and the plan JSON")
    parser.add_argument(
        "--reviewed", action="store_true", help="Confirm you checked the inventory before export"
    )
    ns = parser.parse_args(args)
    try:
        if ns.input.stat().st_size > 1_000_000:
            raise ValueError("Input exceeds 1 MB.")
        text = ns.input.read_text(encoding="utf-8-sig")
        data = (
            from_csv(text)["draft"]
            if ns.input.suffix.lower() == ".csv"
            else json.loads(text, object_pairs_hook=_unique_keys)
        )
        if not isinstance(data, dict):
            raise ValueError("Expected a project object.")
        for field, value in (
            ("customer", ns.company),
            ("name", ns.name),
            ("block", ns.block),
            ("dns", ns.dns),
        ):
            if value is not None:
                data[field] = value
        if ns.reserve:
            if not isinstance(data.get("reserved", []), list):
                raise ValueError("Reserved space must be a list of CIDRs.")
            data["reserved"] = data.get("reserved", []) + ns.reserve
        data["acknowledged"] = ns.reviewed
        doc = Project.model_validate(data)
        plan = plan_project(doc)
        print(
            json.dumps(
                {
                    **plan["summary"],
                    "checks": len(plan["audit"]),
                    "errors": plan["errors"],
                    "warnings": plan["warnings"],
                },
                indent=2,
            )
        )
        if plan["errors"]:
            return 2
        if ns.out:
            if not ns.reviewed:
                raise ValueError("Review the inventory and run with --reviewed to export.")
            item = dict(
                project_id=0,
                number=0,
                status="UNSAVED DRAFT",
                payload=doc.model_dump(),
                output=plan,
                events=[],
            )
            internal, external = handover(item), customer_file(item)
            ns.out.mkdir(parents=True, exist_ok=False, mode=0o700)
            (ns.out / "engineering.zip").write_bytes(internal)
            (ns.out / "proposal.zip").write_bytes(external)
            (ns.out / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf8")
    except ValidationError as error:
        issue = error.errors()[0]
        parser.error(" / ".join(map(str, issue["loc"])) + " · " + issue["msg"])
    except (ValueError, OSError, RecursionError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
