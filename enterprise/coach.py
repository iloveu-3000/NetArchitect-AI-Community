"""Small grounded follow-up questions. Answers use the same plan as the handover."""

import re

from pydantic import Field

from designer.models import Form
from enterprise.models import Project
from enterprise.planning import plan_project


class Question(Form):
    project: Project
    site: int = Field(ge=1, le=12)
    question: str = Field(min_length=3, max_length=250)


def explain(query):
    project = query.project
    i = query.site - 1
    if i >= len(project.sites) or not project.acknowledged:
        raise ValueError("Choose a reviewed site.")
    plan = plan_project(project)
    site = plan["sites"][i]
    hw = site["hardware"]
    text = query.question.casefold()
    groups = [a for a in site["allocations"] if not a["infra"]]
    change = re.findall(r"(?<![\d.-])(\d+(?:\.\d+)?)\s*%", text)
    if "growth" in text and len(change) == 1:
        candidate = project.model_dump()
        candidate["sites"][i]["growth"] = float(change[0])
        candidate["sites"][i]["positions"] = None
        alt = plan_project(Project(**candidate))
        hs = alt["sites"][i]["hardware"]
        reply = (
            f"With {change[0]}% growth at {site['name']}, the company forecast changes from "
            f"{plan['summary']['forecast']} to {alt['summary']['forecast']} endpoints. "
            f"This office would need {hs['ports']} access ports and {hs['aps']} APs. "
            f"The modeled total would be SGD {alt['summary']['cost']:,.2f}. "
            "To use this scenario, edit the site growth and calculate a new design."
        )
        return reply + " " + " ".join(alt["errors"])
    if re.search(r"\b(cost|price|budget|spend|expensive|cheaper)\b", text):
        parts = [f"{p['qty']} × {p['item']} at SGD {p['unit']:,.2f}" for p in hw["bom"]]
        return (
            ". ".join(parts)
            + f". Site subtotal SGD {hw['total']:,.2f}. Check supplier pricing and service exclusions."
        )
    if re.search(r"\b(power|poe|watts?)\b", text):
        return " ".join(
            f"SW{b['id']} draws {b['watts']} W in the forecast. With {project.catalog.reserve}% reserve, allow {b['required']} W of {hw['budget']} W."
            for b in hw["boxes"]
        )
    if re.search(r"\b(aps?|wi-?fi|wireless)\b", text):
        return (
            f"{hw['wifi']} forecast wireless clients at {project.catalog.clients_per_ap} clients per AP "
            f"require {site['capacity']['density']} APs. Area needs {site['capacity']['area']}. "
            f"Taking the larger estimate and the site minimum gives {hw['aps']}. Verify with a survey."
        )
    if re.search(r"\b(backup|wan|routing|ospf|failover)\b", text):
        if project.edge_pair:
            return (
                plan["architecture"]
                + ". HSRPv2 protects the gateway. "
                + ("Both routers relay to external DHCP." if project.dhcp_servers else "R1 serves DHCP.")
                + " Test upstream and lease failures separately."
            )
        return (
            plan["architecture"]
            + ". "
            + (
                "Prefer cost 10 and use cost 100 if the primary tunnel fails. The router is still a single point of failure."
                if project.backup and plan["links"]
                else "There is no backup path in this design."
            )
        )
    if re.search(r"\b(guest|guests|isolation|firewall|policy)\b", text) and "/" not in text:
        names = ", ".join(a["department"] for a in groups if a["isolated"])
        return (
            f"Outbound access to {project.block} is blocked for {names} in the LAN draft."
            if names
            else "No department has an outbound company block."
        ) + " Test exceptions and internet egress separately."
    matches = [
        a
        for a in groups
        if re.search(r"(?<!\w)" + re.escape(a["department"].casefold()) + r"(?!\w)", text)
    ]
    if not matches and re.search(r"\b(ips?|address|subnet|prefix|dhcp)\b", text):
        matches = groups
    if matches:
        return " ".join(
            f"{a['department']} has {a['current_devices']} devices. With {a['growth_percent']:g}% growth and {a['gateway_count']} gateway addresses it needs {a['required_ips']} usable addresses. {a['subnet']} gives {a['usable_addresses']}, leaving {a['spare_addresses']} spare."
            for a in matches
        )
    return "Ask about a department’s subnet, the site budget, power, wireless, backup paths or a growth percentage."
