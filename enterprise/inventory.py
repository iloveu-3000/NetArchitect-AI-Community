"""Compare a sanitized interface summary against the selected site's gateways."""

import re
from ipaddress import IPv4Interface
from typing import Literal

from pydantic import Field

from designer.models import Form
from enterprise.models import Project

COMMANDS = {"ios": "show ip interface brief", "junos": "show interfaces terse"}
SAMPLES = {
    "ios": "GigabitEthernet0/0.120 10.42.0.1 YES manual up up\nGigabitEthernet0/0.110 10.42.0.129 YES manual down down",
    "junos": "irb.120 up up inet 10.42.0.1/25\nirb.110 up down inet 10.42.0.129/26",
}


class Snapshot(Form):
    project: Project
    site: int = Field(ge=1, le=12)
    role: Literal["gateway", "R1", "R2"] = "gateway"
    os: Literal["ios", "junos"]
    text: str = Field(min_length=1, max_length=30000)


def parse(platform, text):
    interfaces = []
    for line in text.splitlines():
        fields = line.split()
        if not fields or not re.fullmatch(r"[\w./:-]{1,70}", fields[0]):
            continue
        if platform == "ios" and len(fields) >= 6 and fields[2].upper() in ("YES", "NO"):
            address, up = fields[1], fields[-2:] == ["up", "up"]
        elif platform == "junos" and len(fields) >= 5 and fields[3] == "inet":
            address, up = fields[4], fields[1:3] == ["up", "up"]
        else:
            continue
        try:
            ip = IPv4Interface(address)
        except ValueError:
            continue
        interfaces.append(
            dict(
                interface=fields[0],
                ip=str(ip.ip),
                prefix=ip.network.prefixlen if "/" in address else None,
                up=up,
            )
        )
    if not interfaces:
        raise ValueError(
            "No recognized IPv4 interfaces. Select the matching format and check the summary."
        )
    return interfaces


def compare(site, platform, text, role="gateway"):
    if role != "gateway" and not site.get("paired"):
        raise ValueError("Select a gateway pair to compare individual interfaces.")
    interfaces = parse(platform, text)
    result = []
    for row in site["allocations"]:
        expected = row["first_usable"] if role == "gateway" else row["edges"][int(role[1]) - 1]
        matches = [i for i in interfaces if i["ip"] == expected]
        verdict = (
            "Missing"
            if not matches
            else "Duplicate"
            if len(matches) > 1
            else "Down"
            if not matches[0]["up"]
            else "Wrong prefix"
            if matches[0]["prefix"] not in (None, row["prefix"])
            else "Address up"
        )
        result.append(
            dict(
                department=row["department"],
                expected=expected,
                interface=", ".join(i["interface"] for i in matches),
                verdict=verdict,
            )
        )
    return result
