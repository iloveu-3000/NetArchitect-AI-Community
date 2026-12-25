"""Exercise planned VLAN tags and gateway addresses on an internal two-node Docker trunk."""

import argparse
import json
import uuid
from contextlib import ExitStack
from ipaddress import IPv4Network
from pathlib import Path

from enterprise.models import Project
from enterprise.planning import plan_project
from labs.failover import docker
from planner.request import _unique_keys


def select_site(path, site):
    if not 0 < path.stat().st_size <= 1_000_000:
        raise ValueError("Use a project JSON file under 1 MB.")
    body = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_keys)
    if not isinstance(body, dict):
        raise ValueError("Use a project object.")
    body["acknowledged"] = True
    plan = plan_project(Project.model_validate(body))
    if plan["errors"] or not 1 <= site <= len(plan["sites"]):
        raise ValueError("Choose a site on a valid plan.")
    return plan["simulation"]["design"], plan["sites"][site - 1]["allocations"]


def run(path, site=1):
    design, networks = select_site(path, site)
    checks = []
    label = "na-test-" + uuid.uuid4().hex[:10]
    with ExitStack() as cleanup:
        net = docker("network", "create", "--internal", label)
        cleanup.callback(docker, "network", "rm", net)
        nodes = []
        underlay = []
        for _ in range(2):
            node = docker(
                "run",
                "--pull=never",
                "--detach",
                "--network",
                label,
                "--cap-add",
                "NET_ADMIN",
                "--entrypoint",
                "sleep",
                "na-community-bird:local",
                "300",
            )
            cleanup.callback(docker, "rm", "-f", node)
            nodes.append(node)
            underlay.append(
                json.loads(docker("exec", node, "ip", "-j", "-4", "addr", "show", "dev", "eth0"))[0][
                    "addr_info"
                ][0]["local"]
            )
        for i, node in enumerate(nodes):
            ops = [
                f"link add trunk type vxlan id 39 dev eth0 local {underlay[i]} remote {underlay[1 - i]} dstport 4789",
                "link set trunk up",
            ]
            for row in networks:
                subnet = IPv4Network(row["subnet"])
                tag = row["vlan"]
                addr = subnet[-2] if i else subnet[1]
                ops.extend(
                    [
                        f"link add link trunk name v{tag} type vlan id {tag}",
                        f"addr add {addr}/{subnet.prefixlen} dev v{tag}",
                        f"link set v{tag} up",
                    ]
                )
            docker("exec", "-i", node, "ip", "-batch", "-", data="\n".join(ops) + "\n")
        for row in networks:
            tag = row["vlan"]
            addr = str(IPv4Network(row["subnet"])[1])
            reply = docker("exec", nodes[1], "ping", "-I", f"v{tag}", "-c", "1", "-W", "3", addr)
            if " 0% packet loss" not in reply:
                raise RuntimeError(f"Missing reply on VLAN {tag}")
            checks.append(dict(vlan=tag, gateway=addr, passed=True))
        first = networks[0]["vlan"]
        dev = f"v{first}"
        docker("exec", nodes[0], "ip", "link", "set", dev, "down")
        result = docker(
            "exec", nodes[1], "ping", "-I", dev, "-c", "1", "-W", "1", checks[0]["gateway"], check=False
        )
        if "100% packet loss" not in result:
            raise RuntimeError("Expected loss after gateway withdrawal.")
        docker("exec", nodes[0], "ip", "link", "set", dev, "up")
        docker("exec", nodes[1], "ping", "-I", dev, "-c", "1", "-W", "3", checks[0]["gateway"])
    return dict(
        engine="Linux 802.1Q", design=design, site=site, checks=checks, withdrawn=first, restored=True
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--site", type=int, default=1)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.report.exists():
        parser.error("Choose a new report filename.")
    try:
        result = run(args.project, args.site)
    except (ValueError, RecursionError):
        parser.error("Check the project, site number and design blockers.")
    with args.report.open("x", encoding="utf8") as f:
        json.dump(result, f, indent=2)
    print("PASS", len(result["checks"]), "tagged gateway probes, withdrawal and recovery")
