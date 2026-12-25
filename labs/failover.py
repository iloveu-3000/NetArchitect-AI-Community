"""Exercise a selected hub and branch on four isolated Linux routers with BIRD or FRRouting.

No host networking, host mounts, published ports, customer inputs or device credentials.
"""

import argparse
import json
import subprocess
import time
import uuid
from contextlib import ExitStack
from ipaddress import IPv4Network
from pathlib import Path

from enterprise.models import Project
from enterprise.planning import plan_project
from planner.request import _unique_keys


def docker(*args, check=True, data=None):
    p = subprocess.run(
        ["docker", *args], input=data.encode("utf8") if data else None, capture_output=True, timeout=30
    )
    if check and p.returncode:
        raise RuntimeError((p.stderr or p.stdout).decode(errors="replace").strip()[:550])
    return p.stdout.decode(errors="replace").strip()


def select_project(path=None, spoke=2):
    file = Path(path) if path else Path(__file__).resolve().parents[1] / "examples/paired-office.json"
    if not 0 < file.stat().st_size <= 1000000:
        raise ValueError("Use a project file up to 1 MB.")
    raw = json.loads(file.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_keys)
    if not isinstance(raw, dict):
        raise ValueError("Use a project object.")
    raw["acknowledged"] = True
    plan = plan_project(Project.model_validate(raw))
    if plan["errors"] or spoke not in plan["simulation"]["lab_branches"]:
        raise ValueError(
            "Choose a valid paired IPv4 and IPv6 design and an existing branch number from 2 onwards."
        )
    return plan, [link for link in plan["links"] if link["spoke"] == spoke]


def run(image, frr=False, path=None, spoke=2):
    results = []
    plan, (primary, backup) = select_project(path, spoke)
    hub, branch = [IPv4Network(plan["sites"][i]["transit"]) for i in [0, spoke - 1]]
    tag = "na-test-" + uuid.uuid4().hex[:10]
    interfaces = {node: {} for node in ("h1", "h2", "b1", "b2")}
    names = {node: tag + "-" + node for node in interfaces}

    def execute(node, *args, check=True):
        return docker("exec", names[node], *args, check=check)

    with ExitStack() as cleanup:
        ident = docker("network", "create", "--internal", "--ipv6", tag)
        cleanup.callback(docker, "network", "rm", ident)
        underlay = {}
        for node in names:
            ident = docker(
                "run",
                "--pull=never",
                "--detach",
                "--name",
                names[node],
                "--network",
                tag,
                "--cap-add",
                "NET_ADMIN",
                "--sysctl",
                "net.ipv4.ip_forward=1",
                "--sysctl",
                "net.ipv6.conf.all.disable_ipv6=0",
                "--sysctl",
                "net.ipv6.conf.all.forwarding=1",
                "--ulimit",
                "nofile=4096:4096",
                "--entrypoint",
                "sleep",
                image,
                "300",
            )
            cleanup.callback(docker, "rm", "-f", ident)
            underlay[node] = json.loads(execute(node, "ip", "-j", "-4", "addr", "show", "dev", "eth0"))[
                0
            ]["addr_info"][0]["local"]
        # Separate L2 segments inside the internal bridge. No real interfaces are changed.
        for node in names:
            base = "hub" if node.startswith("h") else "branch"
            net = hub if base == "hub" else branch
            role = int(node[1])
            link = primary if role == 1 else backup
            first, other = "localpair", "officewan"
            for dev, vni, peer in [
                (first, 1 if base == "hub" else 2, node[0] + str(3 - role)),
                (other, role + 2, ("b" if base == "hub" else "h") + node[1]),
            ]:
                execute(
                    node,
                    "ip",
                    "link",
                    "add",
                    dev,
                    "type",
                    "vxlan",
                    "id",
                    str(vni),
                    "dev",
                    "eth0",
                    "local",
                    underlay[node],
                    "remote",
                    underlay[peer],
                    "dstport",
                    "4789",
                )
                execute(node, "ip", "link", "set", dev, "up")
            key = "left" if base == "hub" else "right"
            address = link["v6"]["r1" if base == "hub" else "r2"]
            interfaces[node] = {first: (str(net[role]), 5), other: (link[key], link["cost"])}
            config = ["router ospf", f" ospf router-id {net[role]}", " exit"]
            for port, (ip, cost) in interfaces[node].items():
                execute(node, "ip", "addr", "add", ip + "/30", "dev", port)
                config += [
                    "interface " + port,
                    " ip ospf network point-to-point",
                    " ip ospf hello-interval 1",
                    " ip ospf dead-interval 4",
                    f" ip ospf cost {cost}",
                    " ip ospf area 0",
                    " exit",
                ]
            execute(node, "ip", "-6", "addr", "add", address + "/127", "dev", other, "nodad")
            cross = plan["sites"][0 if base == "hub" else spoke - 1]["cross6"]["r" + str(role)]
            execute(node, "ip", "-6", "addr", "add", cross + "/127", "dev", first, "nodad")
            if frr:
                for daemon in ("zebra", "ospfd"):
                    execute(node, "/usr/lib/frr/" + daemon, "-d", "-f", "/dev/null")
                time.sleep(1)
                execute(
                    node,
                    "vtysh",
                    *[arg for c in ["configure terminal", *config, "end"] for arg in ("-c", c)],
                )
            else:
                lines = [
                    f"router id {net[role]};",
                    "protocol device {}",
                    "protocol kernel { ipv4 { export all; }; }",
                    "protocol ospf v2 lab { ipv4 { import all; }; area 0 {",
                ]
                for port, (_, cost) in interfaces[node].items():
                    lines.append(
                        'interface "' + port + '" { type ptp; cost ' + str(cost) + "; hello 1; dead 4; };"
                    )
                lines.append("}; }")
                lines += [
                    "protocol kernel k6 { ipv6 { export all; }; }",
                    "protocol ospf v3 lan6 { ipv6 { import all; }; area 0 {",
                    *lines[4:],
                ]
                docker("exec", "-i", names[node], "tee", "/tmp/lab.conf", data="\n".join(lines) + "\n")
                execute(node, "bird", "-c", "/tmp/lab.conf", "-s", "/tmp/bird.ctl", "-P", "/tmp/bird.pid")
        print(
            execute("h1", "vtysh", "-c", "show version").splitlines()[0]
            if frr
            else execute("h1", "birdc", "-s", "/tmp/bird.ctl", "show status").splitlines()[0],
            flush=True,
        )
        for node, link in (("h1", primary), ("h2", backup)):
            execute(node, "ping", "-6", "-c", "2", "-W", "2", link["v6"]["r2"])
            print("PASS IPv6", node, link["v6"]["prefix"], flush=True)
            results.append(dict(state="peer", family=6, network=link["v6"]["prefix"], passed=True))
        # Probe B1's address on the branch transit. Return traffic must reach H1's transit.
        target = str(branch[1])

        def probe(label, via):
            started = time.monotonic()
            deadline = started + 38
            while time.monotonic() < deadline:
                route = execute("h1", "ip", "route", "get", target, check=False)
                if f"via {via} " in route:
                    reply = execute(
                        "h1", "ping", "-I", str(hub[1]), "-c", "2", "-W", "1", target, check=False
                    )
                    if " 0% packet loss" in reply:
                        if not frr:
                            v6dst = plan["sites"][spoke - 1]["cross6"]["r1"]
                            v6src = plan["sites"][0]["cross6"]["r1"]
                            device = "localpair" if label == "withdrawn" else "officewan"
                            route6 = execute("h1", "ip", "-6", "route", "get", v6dst, check=False)
                            if f"dev {device} " not in route6 or " 0% packet loss" not in execute(
                                "h1", "ping", "-6", "-I", v6src, "-c", "2", "-W", "1", v6dst, check=False
                            ):
                                time.sleep(0.5)
                                continue
                            results.append(dict(state=label, family=6, device=device, passed=True))
                            print("PASS IPv6", label, device, flush=True)
                        elapsed = round(time.monotonic() - started, 2)
                        results.append(
                            dict(
                                state=label, family=4, via=via, passed=True, verification_seconds=elapsed
                            )
                        )
                        print("PASS IPv4", label, via, "verification seconds", elapsed, flush=True)
                        return
                time.sleep(0.7)
            raise RuntimeError(
                label
                + " failed. "
                + (
                    execute("h1", "vtysh", "-c", "show ip ospf neighbor")
                    if frr
                    else execute("h1", "birdc", "-s", "/tmp/bird.ctl", "show ospf neighbors")
                )
                + " "
                + route
            )

        probe("primary", primary["right"])
        wan = next(p for p, (ip, _) in interfaces["h1"].items() if ip == primary["left"])
        execute("h1", "ip", "link", "set", wan, "down")
        probe("withdrawn", str(hub[2]))
        execute("h1", "ip", "link", "set", wan, "up")
        probe("restored", primary["right"])
        return dict(
            engine="FRRouting" if frr else "BIRD",
            topology="hub-to-branch",
            branch=spoke,
            design=plan["simulation"]["design"],
            checks=results,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, help="Private project.json exported by the planner")
    parser.add_argument("--branch", type=int, default=2)
    parser.add_argument("--image", default="na-community-bird:local")
    parser.add_argument(
        "--frr", action="store_true", help="Use a compatible FRRouting image instead of BIRD"
    )
    parser.add_argument("--report", type=Path, help="New JSON file for successful probe results")
    opts = parser.parse_args()
    if opts.report and opts.report.exists():
        parser.error("Choose a new report filename.")
    try:
        result = run(opts.image, opts.frr, opts.project, opts.branch)
    except (ValueError, RecursionError):
        parser.error("Use a valid dual-stack paired project with no blockers. Check the branch number.")
    if opts.report:
        with opts.report.open("x", encoding="utf8") as stream:
            json.dump(result, stream, indent=2)
