"""Portable, disconnected practice topologies. No images or host connections."""

import json
from uuid import NAMESPACE_URL, uuid5


def gns3(site):
    # A pair of VPCS per segment allows a positive and a negative L2 test.
    key = f"netarchitect/s{site['index']}/{site['block']}/" + ",".join(
        str(a["vlan"]) for a in site["allocations"]
    )

    def uid(part):
        return str(uuid5(NAMESPACE_URL, key + "/" + part))

    nodes, links, ports, instructions = [], [], [], []

    def node(name, kind, x, y, properties):
        nodes.append(
            dict(
                name=name,
                node_id=uid(name),
                node_type=kind,
                compute_id="local",
                x=x,
                y=y,
                z=1,
                properties=properties,
                symbol=":/symbols/" + ("vpcs_guest.svg" if kind == "vpcs" else "ethernet_switch.svg"),
            )
        )
        return nodes[-1]["node_id"]

    vlan_rows = [a for a in site["allocations"] if not a["infra"]][:4]
    sw = node("Access", "ethernet_switch", 0, 0, {"ports_mapping": ports})
    for i, a in enumerate(vlan_rows):
        tag = a["vlan"]
        for j, ip in enumerate((a["first_usable"], a["last_usable"])):
            name = f"V{tag}" + ("B" if j else "A")
            host = node(name, "vpcs", 250 if j else -250, 130 * i - 65 * (len(vlan_rows) - 1), {})
            n = len(ports)
            ports.append(dict(name="Ethernet" + str(n), port_number=n, type="access", vlan=tag))
            links.append(
                dict(
                    link_id=uid("link" + str(n)),
                    nodes=[
                        dict(node_id=sw, adapter_number=0, port_number=n),
                        dict(node_id=host, adapter_number=0, port_number=0),
                    ],
                )
            )
            instructions.append(
                f"{name}    ip {ip}/{a['prefix']}    ping {a['first_usable'] if j else a['last_usable']}"
            )
    project = dict(
        name=f"S{site['index']}-VLANs",
        project_id=uid("project"),
        type="topology",
        version="2.2.63",
        revision=9,
        auto_start=False,
        topology=dict(nodes=nodes, links=links, computes=[], drawings=[]),
    )
    return project, instructions


def cml(site):
    # CML 2.x v0.1.0 with a compact IOSv/IOSvL2 trunk per site.
    idx = site["index"]
    mgmt = next(a for a in site["allocations"] if a["infra"])
    switch = [f"hostname S{idx}-LAB-SW"]
    for a in site["allocations"]:
        switch += [f"vlan {a['vlan']}", " exit"]
    for port in range(2 if site.get("paired") else 1):
        switch += [
            f"interface GigabitEthernet0/{port}",
            " switchport trunk encapsulation dot1q",
            " switchport mode trunk",
            " switchport trunk allowed vlan " + ",".join(str(a["vlan"]) for a in site["allocations"]),
            " no shutdown",
            " exit",
        ]
    switch += [
        f"interface Vlan{mgmt['vlan']}",
        f" ip address {site['hardware']['management'][0]['ip']} {mgmt['subnet_mask']}",
        " no shutdown",
        " exit",
        "end",
    ]
    nodes = []
    links = [dict(id="l0", n1="n0", n2="n1", i1="i1", i2="i1", label="LAN trunk")]
    devices = [("iosv", site["configs"][f"S{idx}-R1.cfg"]), ("iosvl2", "\n".join(switch) + "\n")]
    if site.get("paired"):
        devices.append(("iosv", site["configs"][f"S{idx}-R2.cfg"]))
        links.append(dict(id="l1", n1="n2", n2="n1", i1="i1", i2="i2", label="Standby trunk"))
    for i, (definition, config) in enumerate(devices):
        interfaces = [dict(id="i0", label="Loopback0", type="loopback")]
        interfaces += [
            dict(id="i" + str(n + 1), label=f"GigabitEthernet0/{n}", slot=n, type="physical")
            for n in range(4)
        ]
        nodes.append(
            dict(
                id=f"n{i}",
                label=f"S{idx}-" + ("R1", "SW", "R2")[i],
                node_definition=definition,
                x=-130 + 260 * i,
                y=0,
                interfaces=interfaces,
                configuration=config,
                tags=[],
                cpu_limit=100,
                cpus=1,
                ram=768 if i else 512,
                hide_links=False,
                boot_disk_size=0,
                data_volume=0,
            )
        )
    return dict(
        lab=dict(
            title=f"S{idx} LAN trunk",
            description="Isolated Cisco reference lab",
            notes="Ping " + mgmt["first_usable"] + " from SW.",
            version="0.1.0",
        ),
        links=links,
        nodes=nodes,
    )


def export(archive, site):
    g, instructions = gns3(site)
    prefix = f"labs/S{site['index']}/"
    archive.writestr(prefix + g["name"] + ".gns3", json.dumps(g, indent=2))
    # Preserve the familiar CML order for manual review.
    import yaml

    archive.writestr(prefix + "trunk.yaml", yaml.safe_dump(cml(site), sort_keys=False))
    archive.writestr(
        prefix + "README.txt",
        "\n".join(
            [
                "Extract first. Open the .gns3 project with GNS3 2.2. It uses built-in Ethernet switch and VPCS nodes.",
                "Start all nodes. Set EACH address before running the ping commands below. First four user VLANs only.",
                "These are isolated test addresses. A host takes the gateway address. No router or external network is attached.",
                *instructions,
                "For a negative test, move one port to a different VLAN, repeat the same ping, then restore it.",
                "CML 2.x: import trunk.yaml with licensed IOSv and IOSvL2 images. Check the trunk, then ping",
                "the management gateway from the switch. This Cisco reference lab omits WAN, APs and physical port maps.",
                "Only use disposable projects. Neither import verifies hardware support or grants change approval.",
            ]
        ),
    )
