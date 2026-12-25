"""Independent whole-project supplier comparisons, kept out of the customer proposal."""

import csv
import re
from collections import Counter
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from io import StringIO
from typing import Annotated

from pydantic import Field, StringConstraints

from designer.export import csv_bytes
from designer.models import Form, Label
from enterprise.models import Project

EXTRAS = ("Installation and cabling", "Licences and support year 1", "Warranty and freight")
HEADER = [
    "supplier",
    "reference",
    "issued",
    "expires",
    "currency",
    "sgd_per_unit",
    "tax_percent",
    "item",
    "quantity",
    "unit_price",
    "available",
]


class Compare(Form):
    project: Project
    sheets: list[Annotated[str, StringConstraints(max_length=24000)]] = Field(
        default_factory=list, max_length=4
    )


class Supplier(Form):
    name: Label
    reference: Label


def required(plan):
    amounts = Counter()
    for site in plan["sites"]:
        for row in site["hardware"]["bom"]:
            amounts[row["item"]] += row["qty"]
    if set(amounts) & set(EXTRAS):
        raise ValueError("Use distinct equipment names.")
    for item in EXTRAS:
        amounts[item] = 1
    return amounts


def template(plan):
    return csv_bytes(
        [
            HEADER,
            *[
                ["", "", "", "", "SGD", "1", "", item, qty, "", ""]
                for item, qty in required(plan).items()
            ],
        ]
    )


def number(value, precision, limit):
    if (
        not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1," + str(precision) + r"})?", value)
        or Decimal(value) > limit
    ):
        raise ValueError("Check decimal values, tax, exchange rates and unit prices.")
    return Decimal(value)


def money(value):
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def parse(sheet, parts):
    try:
        rows = list(csv.reader(StringIO(sheet.lstrip("\ufeff")), strict=True))
    except csv.Error:
        raise ValueError("Invalid CSV quoting.") from None
    if (
        len(rows) != len(parts) + 1
        or rows[0] != HEADER
        or any(len(r) != len(HEADER) or r[:7] != rows[1][:7] for r in rows[1:])
    ):
        raise ValueError("Keep the original header, one row per item and consistent quote details.")
    supplier, reference, issued, expires, currency, rate, tax = rows[1][:7]
    data = Supplier(name=supplier, reference=reference)
    if not date.fromisoformat(issued) <= date.today() <= date.fromisoformat(expires):
        raise ValueError("Use a current quote. Check issue and expiry dates.")
    if currency not in ("SGD", "USD", "EUR", "GBP", "MYR", "THB", "AUD", "JPY"):
        raise ValueError("Unsupported currency.")
    fx = number(rate, 8, 1000)
    vat = number(tax, 4, 100)
    if not fx or currency == "SGD" and fx != 1:
        raise ValueError("Enter SGD per currency unit. SGD requires a rate of 1.")
    seen = set()
    shortages = []
    lines = []
    for row in rows[1:]:
        item, qty, unit, available = row[7:]
        if item in seen or item not in parts or str(parts[item]) != qty:
            raise ValueError("Quote items or quantities differ from the current BOM.")
        seen.add(item)
        price = number(unit, 2, 100000000)
        if not re.fullmatch("[0-9]{1,7}", available) or (item not in EXTRAS and price == 0):
            raise ValueError("Include available quantities and positive equipment prices.")
        if int(available) < int(qty):
            shortages.append(item)
        lines.append([item, int(qty), price, available, money(price * fx * int(qty))])
    subtotal = sum(x[-1] for x in lines)
    taxes = money(subtotal * vat / 100)
    total = subtotal + taxes
    report = [
        ["Supplier", "Reference", "Issued", "Expires", "Currency", "SGD per unit", "Tax percent"],
        [data.name, data.reference, issued, expires, currency, rate, tax],
        [],
        ["Item", "Requested", "Unit price " + currency, "Available", "Subtotal SGD"],
        *lines,
        [],
        ["Subtotal SGD", subtotal],
        ["Tax SGD", taxes],
        ["First year SGD", total],
        ["Availability", "Review shortages" if shortages else "Reported available"],
    ]
    return dict(
        supplier=data.name,
        reference=data.reference,
        expires=expires,
        currency=currency,
        subtotal=float(subtotal),
        tax=float(taxes),
        total=float(total),
        shortages=shortages,
        csv=csv_bytes(report).decode("utf-8-sig"),
    )


def compare(request, plan):
    parts = required(plan)
    offers = [parse(s, parts) for s in request.sheets]
    if len({(o["supplier"].casefold(), o["reference"].casefold()) for o in offers}) != len(offers):
        raise ValueError("Duplicate supplier reference.")
    return dict(
        template=template(plan).decode("utf-8-sig"),
        offers=sorted(offers, key=lambda o: (bool(o["shortages"]), o["total"])),
        blockers=plan["errors"],
    )
