"""Check one current, saved design and its evidence for an independent pilot review."""

import json
from datetime import date

from pydantic import Field, ValidationError

from designer.models import Form
from enterprise import __version__, field, procurement
from enterprise.models import Project
from enterprise.planning import plan_project


class Submission(Form):
    text: str = Field(max_length=300000)
    quote: str = Field(default="", max_length=24000)


def inspect_revision(record, submission):
    doc = Project.model_validate(record["payload"])
    plan = plan_project(doc)
    if not submission.text:
        raise ValueError("Select the completed field evidence file.")
    report = field.evaluate(doc, plan, submission.text)
    issues = report["issues"]
    current = max(r["number"] for r in record["history"]) == record["number"]
    same = json.loads(json.dumps(plan)) == record["output"]
    approved = bool(
        record["status"] == "APPROVED"
        and record["author"]
        and record["reviewer"]
        and record["author"] != record["reviewer"]
    )
    if not current:
        issues.append("A newer revision exists. Open that revision and repeat the checks.")
    if not same or not doc.acknowledged:
        issues.append("Recalculate and save a reviewed revision using this version.")
    if not approved:
        issues.append("An engineer must submit this revision and a separate reviewer must approve it.")
    if not doc.equipment.edge:
        issues.append("Select an exact edge model and recheck the installation.")
    if any(s["hardware"]["aps"] for s in plan["sites"]) and not doc.equipment.ap:
        issues.append("Select an exact AP model and recheck wireless equipment.")
    offer = None
    if submission.quote:
        try:
            parsed = procurement.parse(submission.quote, procurement.required(plan))
        except ValidationError:
            raise ValueError("Check supplier name and reference.") from None
        offer = {k: parsed[k] for k in ("expires", "total", "shortages")}
        if parsed["shortages"]:
            issues.append("Confirm availability for all requested items and services.")
        if doc.budget and parsed["total"] > doc.budget:
            issues.append("First-year cost exceeds the recorded budget. Reconcile scope and funding.")
    else:
        issues.append("Attach a current whole-project supplier CSV for this exact equipment list.")
    report.update(
        status="Follow up" if issues else "Evidence ready for independent verification",
        project_id=record["project_id"],
        revision=record["number"],
        checked_on=date.today().isoformat(),
        version=__version__,
        current=current,
        independently_approved=approved,
        calculation_matches=same,
        offer=offer,
        notice="Review the original records and obtain separate authorization for any installation.",
    )
    return report
