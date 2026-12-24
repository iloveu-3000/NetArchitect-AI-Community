"""Use the same office planning engine from a terminal or a build job."""

import argparse
import json
from pathlib import Path

from pydantic import ValidationError

from enterprise import field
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
    parser.add_argument("--ipv6", help="IPv6 company /32 to /56")
    parser.add_argument("--reserve6", action="append", help="Occupied IPv6 prefix")
    parser.add_argument("--edge-pair", action="store_true", help="Two HSRPv2 gateways at each site")
    parser.add_argument(
        "--field", type=Path, help="Check completed field-evidence.json against the reviewed design"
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
        for key, value in (
            ("customer", ns.company),
            ("name", ns.name),
            ("block", ns.block),
            ("dns", ns.dns),
            ("ipv6", ns.ipv6),
        ):
            if value is not None:
                data[key] = value
        if ns.reserve:
            if not isinstance(data.get("reserved", []), list):
                raise ValueError("Reserved space must be a list of CIDRs.")
            data["reserved"] = data.get("reserved", []) + ns.reserve
        if ns.edge_pair:
            data["edge_pair"] = True
        if ns.reserve6:
            if not isinstance(data.get("reserved6", []), list):
                raise ValueError("IPv6 exclusions must be a list.")
            data["reserved6"] = data.get("reserved6", []) + ns.reserve6
        data["acknowledged"] = ns.reviewed
        doc = Project.model_validate(data)
        plan = plan_project(doc)
        if ns.field:
            if not ns.reviewed or ns.out or not 0 < ns.field.stat().st_size <= 300000:
                raise ValueError(
                    "Use --reviewed and a completed evidence file up to 300 KB without --out."
                )
            result = field.evaluate(doc, plan, ns.field.read_text(encoding="utf-8-sig"))
            print(json.dumps(result, indent=2))
            return 3 if result["issues"] else 0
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
