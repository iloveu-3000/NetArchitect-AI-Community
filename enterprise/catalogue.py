"""Source-linked, selectable engineering profiles. Prices are provided by the project."""

from typing import Literal

from pydantic import Field, model_validator

from designer.models import Form, Price

CISCO = "https://www.cisco.com/c/en/us/products/collateral/"
FORTINET = "https://www.fortinet.com/content/dam/fortinet/assets/data-sheets/Fortinet_Product_Matrix.pdf"
OPTICS = CISCO + "interfaces-modules/transceiver-modules/data_sheet_c78-455693.html"
INVENTORY = {}


def add(role, model, vendor, source, summary, **ratings):
    INVENTORY[model] = dict(
        role=role, model=model, vendor=vendor, source=source, summary=summary, **ratings
    )


for ports in (24, 48):
    add(
        "backbone",
        f"C9500-{ports}Y4C",
        "Cisco",
        CISCO + "switches/catalyst-9500-series-switches/nb-06-cat9500-ser-data-sheet-cte-en.html",
        f"{ports} × 1/10/25G · 4 × 40/100G",
        ports=ports,
    )
add(
    "backbone",
    "EX4400-24X",
    "Juniper",
    "https://www.juniper.net/gb/en/products/switches/ex-series/ex4400-line-of-ethernet-switches-datasheet.html",
    "24 × 1/10G SFP+",
    ports=24,
)
add(
    "backbone",
    "JL658A",
    "HPE Aruba",
    "https://support.hpe.com/hpesc/public/api/document/a00073540enw#page=49",
    "6300M · 24 SFP+ and 4 SFP56",
    ports=24,
)
for slots, height in (("1N1S", 1), ("2N2S", 2)):
    for suffix, speed in (("6T", 1900), ("4T2X", 6600 if height == 1 else 9300)):
        add(
            "edge",
            f"C8300-{slots}-{suffix}",
            "Cisco",
            CISCO + "routers/catalyst-8300-series-edge-platforms/datasheet-c78-744088.html",
            f"{height}U · IPsec IMIX {speed} Mbps, autonomous mode",
            height=height,
            mbps=speed,
        )
for name, rate in (("70F", 800), ("70G", 1300), ("80F", 900), ("90G", 2200)):
    add(
        "firewall",
        "FG-" + name,
        "Fortinet",
        FORTINET,
        f"Threat protection · {rate} Mbps enterprise mix",
        mbps=rate,
    )
for model, slug, watts in (
    ("U6-Lite", "u6-lite", 12),
    ("U6-Pro", "u6-pro", 13),
    ("U6+", "u6-plus", 9),
    ("U7-Pro", "u7-pro", 21),
):
    tri = watts == 21
    add(
        "ap",
        model,
        "Ubiquiti",
        "https://techspecs.ui.com/unifi/wifi/" + slug,
        f"{watts} W max · " + ("1/2.5G · 2.4/5/6 GHz" if tri else "1G · 2.4/5 GHz"),
        watts=watts,
        reserve=30 if tri else 16,
        bands=["2.4", "5", "6"] if tri else ["2.4", "5"],
    )
for sku, slug, n in (
    ("CCR2116-12G-4S+", "ccr2116_12g_4splus", 4),
    ("CCR2004-1G-12S+2XS", "ccr2004_1g_12s_2xs", 12),
):
    add(
        "reference",
        sku,
        "MikroTik",
        "https://mikrotik.com/product/" + slug,
        f"{n} SFP+ ports · RouterOS reference only",
    )


class Equipment(Form):
    edge: str = Field(default="", max_length=32)
    ap: str = Field(default="", max_length=32)
    firewall: str = Field(default="", max_length=32)
    firewall_price: Price = 950
    core: str = Field(default="C9500-24Y4C", max_length=32)
    core_price: Price = 5800
    distribution: str = Field(default="EX4400-24X", max_length=32)
    distribution_price: Price = 2900
    optic_price: Price = 100

    @model_validator(mode="after")
    def check(self):
        for key in ("edge", "ap", "firewall", "core", "distribution"):
            value = getattr(self, key)
            expected = "backbone" if key in ("core", "distribution") else key
            if expected != "backbone" and not value:
                continue
            if INVENTORY.get(value, {}).get("role") != expected:
                raise ValueError(f"Choose a supported {key} model.")
        for key in ("firewall_price", "core_price", "distribution_price", "optic_price"):
            if getattr(self, key) != round(getattr(self, key), 2):
                raise ValueError("Use unit prices to two decimal places.")
        return self


class Fabric(Form):
    mode: Literal["branch", "collapsed", "campus"] = "branch"
    medium: Literal["OM3", "OS2"] = "OM3"
    longest_m: int = Field(default=90, ge=1, le=20000)

    def nodes(self):
        return {"branch": [], "collapsed": ["C1", "C2"], "campus": ["C1", "C2", "D1", "D2"]}[self.mode]


def size(doc):
    chosen = doc.equipment
    if chosen.ap:
        doc.catalog.ap_watts = INVENTORY[chosen.ap]["reserve"]
    for office in doc.sites:
        if office.fabric.nodes() and not doc.edge_pair:
            raise ValueError(f"{office.name} · Select paired edge routers for redundant switching.")
    if doc.offer:
        for slot in ("ap", "router500", "router1000"):
            model = chosen.ap if slot == "ap" else chosen.edge
            if model and doc.offer.lines[slot].sku != model:
                raise ValueError(
                    f"Supplier {slot} SKU differs from the named model. Detach or replace the offer."
                )


def price(hw, label, qty, unit):
    hw["bom"].append(dict(item=label, qty=qty, unit=unit, total=round(qty * unit, 2)))


def assign(site, office, project, plan):
    p = project.equipment
    hw = site["hardware"]
    bom = hw["bom"]
    count = bom[0]["qty"]
    racks = []
    speed = office.mbps
    name = site["name"]
    if p.edge:
        edge = INVENTORY[p.edge]
        bom[0]["item"] = p.edge
        for r in range(1, count + 1):
            racks.extend([f"Edge R{r} · {p.edge} · U{i + 1}" for i in range(edge["height"])])
        if speed > edge["mbps"]:
            plan["errors"].append(f"{name} · Edge IPsec planning limit exceeded.")
    else:
        racks = [f"Edge R{r} · assumed 1U" for r in range(1, count + 1)]
    if p.ap and hw["aps"]:
        ap = INVENTORY[p.ap]
        bom[2]["item"] = p.ap
        if office.physical.band not in ap["bands"]:
            plan["errors"].append(
                f"{name} · {p.ap} does not support the selected {office.physical.band} GHz band."
            )
        if p.ap == "U7-Pro":
            plan["warnings"].append(f"{name} · 1G access ports constrain the U7-Pro 2.5G interface.")
    if p.firewall:
        price(hw, p.firewall, count, p.firewall_price)
        racks.extend([f"FW{r + 1} · {p.firewall} · allow 1U shelf" for r in range(count)])
        if speed > INVENTORY[p.firewall]["mbps"]:
            plan["errors"].append(
                f"{name} · {p.firewall} threat-protection rating is below {speed} Mbps on a single surviving appliance."
            )
    for device in office.fabric.nodes():
        racks.append(device + " · " + (p.core if device.startswith("C") else p.distribution))
    if office.fabric.nodes():
        price(hw, p.core + " · core", 2, p.core_price)
        if office.fabric.mode == "campus":
            price(hw, p.distribution + " · distribution", 2, p.distribution_price)
    hw["rack_devices"] = racks
    return racks
