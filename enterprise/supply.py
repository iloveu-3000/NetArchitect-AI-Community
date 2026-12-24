"""Version 4 equipment library and supplier quote exchange. All money is SGD."""

import csv
import re
from datetime import date
from decimal import Decimal
from io import StringIO

from pydantic import Field, model_validator

from designer.models import Form, Label

CISCO = "https://www.cisco.com/c/en/us/products/collateral/switches/catalyst-9200-series-switches/nb-06-cat9200-ser-data-sheet-cte-en.html"
JUNIPER = "https://networkingdocs.hpe.com/documentation/us/en/hardware/ex3400/topics/topic-map/ex3400-power-system.html"
PROFILES = {}


def register(code, vendor, name, models, watts, uplink, supply, prices):
    PROFILES[code] = dict(
        vendor=vendor,
        name=name,
        uplink=uplink,
        source=CISCO if vendor == "Cisco" else JUNIPER,
        parts=[
            dict(
                slot="switch" + str(size), sku=sku, ports=size, poe=power, psu=psu, height=1, price=price
            )
            for size, sku, power, psu, price in zip((24, 48), models, watts, supply, prices, strict=True)
        ],
    )


for suffix, speed, premium in (("4G", "4 × 1G", 0), ("4X", "4 × 1/10G", 200)):
    for low in (False, True):
        register(
            suffix + ("-PL" if low else ""),
            "Cisco",
            f"Catalyst 9200L · {speed}" + (" · lower 48-port power" if low else ""),
            ("C9200L-24P-" + suffix, "C9200L-48" + ("PL" if low else "P") + "-" + suffix),
            (370, 370 if low else 740),
            speed,
            ("600 W", "600 W" if low else "1 kW"),
            (930 + premium, (1420 if low else 1650) + premium),
        )
register(
    "EX3400",
    "Juniper",
    "EX3400 · SFP+ uplinks",
    ("EX3400-24P", "EX3400-48P"),
    (370, 740),
    "4 × 1/10G",
    ("600 W", "920 W"),
    (990, 1710),
)

# Ratings with one default PSU. The SGD figures are editable scenario inputs.
for suffix, speed, adder in (("4G", "4 × 1G", 0), ("4X", "4 × 1/10G", 200)):
    register(
        "DATA-" + suffix,
        "Cisco",
        f"Catalyst 9200L · {speed} · data only",
        (f"C9200L-24T-{suffix}", f"C9200L-48T-{suffix}"),
        (0, 0),
        speed,
        ("125 W", "125 W"),
        (740 + adder, 1220 + adder),
    )
    for full in (False, True):
        code = "9300L-" + suffix + ("-PF" if full else "")
        register(
            code,
            "Cisco",
            f"Catalyst 9300L · {speed}" + (" · 890 W on 48 ports" if full else " · 505 W"),
            (f"C9300L-24P-{suffix}", f"C9300L-48{'PF' if full else 'P'}-{suffix}"),
            (505, 890 if full else 505),
            speed,
            ("715 W", "1100 W" if full else "715 W"),
            (1850 + adder, (2980 if full else 2450) + adder),
        )
        PROFILES[code]["source"] = CISCO.replace("9200", "9300")

for low in (False, True):
    code = "9200-NM" + ("-PL" if low else "")
    register(
        code,
        "Cisco",
        "Catalyst 9200 · modular 4G" + (" · lower 48-port power" if low else ""),
        ("C9200-24P", "C9200-48PL" if low else "C9200-48P"),
        (370, 370 if low else 740),
        "C9200-NM-4G · 4 × 1G",
        ("600 W", "600 W" if low else "1 kW"),
        (1300, 1880 if low else 2190),
    )
    PROFILES[code]["module"] = "C9200-NM-4G"

SLOTS = ("switch24", "switch48", "router500", "router1000", "ap")
HEADER = ["supplier", "reference", "issued", "expires", "currency", "slot", "sku", "unit_price"]


def profile(vendor, code):
    value = PROFILES.get(code or ("4G" if vendor == "Cisco" else "EX3400"))
    if not value or vendor != value["vendor"]:
        raise ValueError("Choose a matching switch family and model.")
    return value


class Line(Form):
    sku: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_./+-]{0,69}$")
    cents: int = Field(gt=0, le=100000000)


class Offer(Form):
    supplier: Label
    reference: Label
    issued: str = Field(pattern=r"^\d{4}-\d\d-\d\d$")
    expires: str = Field(pattern=r"^\d{4}-\d\d-\d\d$")
    lines: dict[str, Line] = Field(min_length=5, max_length=5)

    @model_validator(mode="after")
    def valid(self):
        if set(self.lines) != set(SLOTS):
            raise ValueError("Provide one line for each of the five equipment roles.")
        if date.fromisoformat(self.issued) > date.today() or date.fromisoformat(
            self.expires
        ) < date.fromisoformat(self.issued):
            raise ValueError("Check the supplier issue date and expiry.")
        return self

    def prices(self, selected):
        for part in selected["parts"]:
            if self.lines[part["slot"]].sku != part["sku"]:
                raise ValueError("The quoted switch SKU does not match the selected catalogue.")
        return {key: line.cents / 100 for key, line in self.lines.items()}


class Sheet(Form):
    code: str = Field(max_length=16)
    text: str = Field(max_length=16000)


def read_quote(sheet):
    if sheet.code not in PROFILES:
        raise ValueError("Select an equipment catalogue.")
    try:
        rows = list(csv.reader(StringIO(sheet.text.lstrip("\ufeff")), strict=True))
    except csv.Error:
        raise ValueError("Invalid CSV quoting.") from None
    if len(rows) != 6 or rows[0] != HEADER:
        raise ValueError("Use the supplied template with its header and all five price rows.")
    lines = {}
    for row in rows[1:]:
        if len(row) != 8 or row[:5] != rows[1][:5] or row[4] != "SGD":
            raise ValueError("Use one dated supplier offer and SGD currency throughout.")
        slot, sku, amount = row[5:]
        if slot not in SLOTS or slot in lines or not re.fullmatch(r"[0-9]{1,7}(?:\.[0-9]{1,2})?", amount):
            raise ValueError(
                "Check the equipment roles and positive decimal prices. Duplicates are invalid."
            )
        lines[slot] = Line(sku=sku, cents=int(Decimal(amount) * 100))
    supplier, reference, issued, expires = rows[1][:4]
    offer = Offer(supplier=supplier, reference=reference, issued=issued, expires=expires, lines=lines)
    if date.fromisoformat(offer.expires) < date.today():
        raise ValueError("This supplier quote expired. Request updated prices.")
    return dict(offer=offer, prices=offer.prices(PROFILES[sheet.code]))


def equip(site, doc):
    hw = site["hardware"]
    selected = profile(doc.vendor, doc.series)
    for choice in hw["options"]:
        part = next(p for p in selected["parts"] if p["ports"] == choice["width"])
        choice.update({k: v for k, v in part.items() if k != "price"})
    picked = next(o for o in hw["options"] if o["width"] == hw["width"])
    hw.update(model=picked["sku"], uplink=selected["uplink"], source=selected["source"])
    hw["bom"][1]["item"] = picked["sku"] + " · single PSU"
    if doc.offer:
        keys = ["router" + str(hw["speed"]), picked["slot"], "ap"]
        for row, key in zip(hw["bom"], keys):
            row["item"] = doc.offer.lines[key].sku
    if selected.get("module"):
        hw["bom"][1]["item"] += " + " + selected["module"] + " bundle"
    return picked
