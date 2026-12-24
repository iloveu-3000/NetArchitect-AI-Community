"""Render a generic IOS-style draft from validated numbers and synthetic identifiers."""

from ipaddress import IPv4Address, IPv4Network

from jinja2 import Environment, StrictUndefined

templates = Environment(undefined=StrictUndefined, autoescape=False, trim_blocks=True, lstrip_blocks=True)
router = templates.from_string("""! REVIEW DRAFT - generic IOS-style LAN edge, no WAN or credentials
hostname S{{ index }}-R{{ role }}
interface GigabitEthernet0/0
 no ip address
 no shutdown
 exit
{% for a in allocations %}
{% if a.isolated %}
ip access-list extended OUTBOUND_{{ a.vlan }}
 permit udp any eq bootpc any eq bootps
{% for server in internal %}
 permit udp {{ a.network_address }} {{ parent_mask(a.subnet) }} host {{ server }} eq domain
 permit tcp {{ a.network_address }} {{ parent_mask(a.subnet) }} host {{ server }} eq domain
{% endfor %}
 deny ip any {{ parent.network_address }} {{ parent.hostmask }}
 permit ip {{ a.network_address }} {{ parent_mask(a.subnet) }} any
 exit
{% endif %}
interface GigabitEthernet0/0.{{ a.vlan }}
 encapsulation dot1Q {{ a.vlan }}
{% if paired %}
 ip address {{ a.edges[role-1] }} {{ a.subnet_mask }}
 standby version 2
 standby {{ a.vlan }} ip {{ a.first_usable }}
 standby {{ a.vlan }} priority {{ 110 if role==1 else 100 }}
 standby {{ a.vlan }} preempt delay minimum 60
{% else %}
 ip address {{ a.first_usable }} {{ a.subnet_mask }}
{% endif %}
{% if relays and not a.infra and a.dhcp.dhcp_start %}
{% for host in relays %}
 ip helper-address {{ host }}
{% endfor %}
{% endif %}
{% if a.isolated %}
 ip access-group OUTBOUND_{{ a.vlan }} in
{% endif %}
 exit
{% if not relays and role == 1 and not a.infra and a.dhcp.dhcp_start %}
ip dhcp excluded-address {{ a.dhcp.excluded[0] }} {{ a.dhcp.excluded[1] }}
ip dhcp pool USERS_{{ a.vlan }}
 network {{ a.network_address }} {{ a.subnet_mask }}
 default-router {{ a.first_usable }}
{% if dns %}
 dns-server {{ dns|join(' ') }}
{% endif %}
 exit
{% endif %}
{% endfor %}
end
""")


def internal_dns(dns, company):
    """Servers inside the company block need an exception in the outbound filters."""
    return [s for s in dns if IPv4Address(s) in IPv4Network(company)]


def render_site(site, company, dns=()):
    idx, rows, hw = site["index"], site["allocations"], site["hardware"]
    configs = {}
    for role in range(1, 3 if site.get("paired") else 2):
        configs[f"S{idx}-R{role}.cfg"] = router.render(
            **site,
            role=role,
            parent=IPv4Network(company),
            parent_mask=lambda cidr: IPv4Network(cidr).hostmask,
            dns=dns,
            internal=internal_dns(dns, company),
        )
    mgmt = next(a for a in rows if a["infra"])
    tags = ",".join(str(t) for t in sorted(a["vlan"] for a in rows))
    ssids = ",".join(str(t) for t in sorted(a["vlan"] for a in rows if a["wifi"] or a["infra"]))
    for box in hw["boxes"]:
        name = f"S{idx}-SW{box['id']}"
        lines = ["! REVIEW DRAFT - verify platform and port numbering", "hostname " + name]
        for row in rows:
            vlan = str(row["vlan"])
            lines += ["vlan " + vlan, " name LAN_" + vlan, " exit"]
        lines += [
            f"interface Vlan{mgmt['vlan']}",
            " ip address " + hw["management"][box["id"] - 1]["ip"] + " " + mgmt["subnet_mask"],
            " no shutdown",
            " exit",
            "ip default-gateway " + mgmt["first_usable"],
        ]
        for uplink in [1, 2] if box["id"] < hw["count"] or site.get("paired") else [1]:
            lines += [
                f"interface GigabitEthernet1/1/{uplink}",
                " switchport mode trunk",
                " switchport trunk allowed vlan " + tags,
                " no shutdown",
                " exit",
            ]
        for port in box["ports"]:
            lines += [f"interface GigabitEthernet1/0/{port['port']}"]
            if port["kind"] == "ap":
                lines += [
                    " switchport mode trunk",
                    f" switchport trunk native vlan {mgmt['vlan']}",
                    " switchport trunk allowed vlan " + ssids,
                ]
            else:
                lines += [" switchport mode access", f" switchport access vlan {port['vlan']}"]
            lines += [" shutdown" if port["future"] else " no shutdown", " exit"]
        if box["free"]:
            first = len(box["ports"]) + 1
            lines += [
                f"interface range GigabitEthernet1/0/{first} - {hw['width']}"
                if box["free"] > 1
                else f"interface GigabitEthernet1/0/{first}",
                " shutdown",
                " exit",
            ]
        configs[name + ".cfg"] = "\n".join([*lines, "end", ""])
    return configs


def verify(site, dns=()):
    hw, rows, idx = site["hardware"], site["allocations"], site["index"]
    nets = [IPv4Network(a["subnet"]) for a in rows]
    configs = site["configs"]
    r = configs[f"S{idx}-R1.cfg"]
    tags = sorted(a["vlan"] for a in rows)
    trunk = " switchport trunk allowed vlan " + ",".join(map(str, tags)) + "\n"
    scope, devices, uplinks, endpoint, acl = True, True, True, True, True
    for a, net in zip(rows, nets):
        vlan, d = a["vlan"], a["dhcp"]
        devices &= (
            f"interface GigabitEthernet0/0.{vlan}\n encapsulation dot1Q {vlan}\n"
            f" ip address {net[2 if site.get('paired') else 1]} {net.netmask}\n" in r
        )
        if d["dhcp_start"]:
            scope &= (
                IPv4Address(d["dhcp_start"]) > IPv4Address(d["excluded"][1])
                and IPv4Address(d["dhcp_end"]) == net[-2]
                and d["dynamic_clients"] <= d["lease_capacity"]
            )
            if site.get("relays"):
                for role in range(1, 3 if site.get("paired") else 2):
                    body = configs[f"S{idx}-R{role}.cfg"]
                    section = body.partition(f"interface GigabitEthernet0/0.{vlan}\n")[2].partition(
                        " exit\n"
                    )[0]
                    scope &= "ip dhcp pool" not in body and all(
                        f" ip helper-address {server}\n" in section for server in site["relays"]
                    )
            else:
                scope &= (
                    f"ip dhcp excluded-address {d['excluded'][0]} {d['excluded'][1]}\n" in r
                    and f"ip dhcp pool USERS_{vlan}\n network {net.network_address} {net.netmask}\n default-router {net[1]}\n"
                    + (f" dns-server {' '.join(dns)}\n" if dns else "")
                    in r
                )
        if a["isolated"]:
            acl &= (
                f" ip access-group OUTBOUND_{vlan} in\n" in r
                and f"ip access-list extended OUTBOUND_{vlan}\n" in r
            )
    for box in hw["boxes"]:
        sw = configs[f"S{idx}-SW{box['id']}.cfg"]
        for uplink in [1, 2] if box["id"] < hw["count"] or site.get("paired") else [1]:
            uplinks &= f"interface GigabitEthernet1/1/{uplink}\n switchport mode trunk\n" + trunk in sw
        uplinks &= all(f"\nvlan {tag}\n" in sw for tag in tags)
        for p in box["ports"]:
            port = sw.partition(f"interface GigabitEthernet1/0/{p['port']}\n")[2].partition(" exit\n")[0]
            if p["kind"] == "ap":
                endpoint &= f" switchport trunk native vlan {p['vlan']}\n" in port
            else:
                endpoint &= f" switchport access vlan {p['vlan']}\n" in port
            endpoint &= (" shutdown\n" if p["future"] else " no shutdown\n") in port.splitlines(
                keepends=True
            )
    return {
        "Separate subnets within the site": all(
            n.subnet_of(IPv4Network(site["block"])) and not any(n.overlaps(other) for other in nets[:i])
            for i, n in enumerate(nets)
        ),
        "Unique VLANs and gateway interfaces": len(set(tags)) == len(tags) and devices,
        "DHCP capacity, exclusions and gateways": scope,
        "Trunks carry every planned VLAN": uplinks,
        "Port assignments and growth reservations": endpoint,
        "Requested outbound filters attached": acl,
        "Switch capacity and PoE margin": all(
            b["required"] <= hw["budget"] and len(b["ports"]) <= hw["width"] for b in hw["boxes"]
        ),
    }
