"""Private, printable engineering summary and formula-free workbook."""

from io import BytesIO
from math import ceil

import pydyf
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from enterprise import __version__


def workbook(record):
    plan = record["output"]
    out = BytesIO()
    book = Workbook()
    book.remove(book.active)
    summary = plan["summary"]
    info = [
        ["Project", record["payload"]["name"]],
        ["Customer", record["payload"]["customer"]],
        ["Status", record["status"]],
        ["Revision", record["number"]],
        ["Planner", plan.get("planner_version", "Historical")],
        ["Pricing", "Planning estimate only. Confirm bundles, stock and support."],
        ["Equipment SGD", summary["cost"]],
        ["Blockers", len(plan["errors"])],
        ["Warning count", len(plan["warnings"])],
    ]

    def sheet(title, header, rows, widths):
        ws = book.create_sheet(title)
        ws.freeze_panes = "B2"
        ws.sheet_view.showGridLines = False
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.print_title_rows = "1:1"
        for j, width in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(j)].width = width
        for i, values in enumerate([header, *rows], 1):
            ws.row_dimensions[i].height = (
                30
                if i == 1
                else min(
                    160,
                    18
                    * max(
                        1, max(ceil(len(str(v)) / (w - 4)) for v, w in zip(values, widths, strict=True))
                    ),
                )
            )
            for j, value in enumerate(values, 1):
                cell = ws.cell(i, j, value)
                if isinstance(value, str):
                    cell.data_type = "s"
                if i > 1 and "SGD" in header[j - 1] and isinstance(value, (float, int)):
                    cell.number_format = "#,##0.00"
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                cell.fill = PatternFill(
                    "solid", fgColor="113941" if i == 1 else "E6F4F1" if i % 2 == 0 else "FFFFFF"
                )
                cell.font = Font(
                    name="Calibri", size=11, bold=i == 1, color="FFFFFF" if i == 1 else "14383F"
                )
        ws.auto_filter.ref = ws.dimensions

    sheet("Overview", ["Private engineering record", "Value"], info, [32, 76])
    equipment = []
    lans = []
    for site in plan["sites"]:
        for line in site["hardware"]["bom"]:
            equipment.append([site["name"], line["item"], line["qty"], line["unit"], line["total"]])
        for row in site["allocations"]:
            d = row["dhcp"]
            lans.append(
                [
                    site["name"],
                    row["department"],
                    row["vlan"],
                    row["subnet"],
                    row["first_usable"],
                    d["dhcp_start"] or "-",
                    d["dhcp_end"] or "-",
                    row["planned_devices"],
                    row.get("v6", {}).get("prefix", "-"),
                ]
            )
    sheet(
        "Equipment",
        ["Site", "Equipment", "Units", "Unit SGD", "Total SGD"],
        equipment,
        [26, 45, 12, 18, 18],
    )
    sheet(
        "Addressing",
        [
            "Site",
            "Department",
            "VLAN",
            "IPv4 LAN",
            "Gateway",
            "Pool start",
            "Pool end",
            "Planned",
            "IPv6",
        ],
        lans,
        [22, 24, 10, 22, 19, 19, 19, 12, 34],
    )
    sheet(
        "Review",
        ["Finding", "Action or evidence"],
        [["Blocker", t] for t in plan["errors"]] + [["Review", t] for t in plan["warnings"]],
        [20, 100],
    )
    book.save(out)
    return out.getvalue()


def brief(record):
    plan = record["output"]
    summary = plan["summary"]
    pdf = pydyf.PDF()
    fonts = pydyf.Dictionary()
    for key, font in [("R", "Helvetica"), ("B", "Helvetica-Bold")]:
        fonts[key] = pydyf.Dictionary(
            {"Type": "/Font", "Subtype": "/Type1", "BaseFont": "/" + font, "Encoding": "/WinAnsiEncoding"}
        )
    navy = "0.06 0.20 0.23"
    pale = "0.92 0.97 0.96"
    teal = "0 0.44 0.41"
    white = "1 1 1"
    red = "0.65 0.14 0.10"
    ref = f"P{record['project_id']} / R{record['number']}" if record["number"] else "UNSAVED"

    def box(x, y, w, h, color):
        stream.append(f"{color} rg {x} {y} {w} {h} re f".encode())

    def text(x, y, value, size=10, color=navy, bold=False, limit=96):
        value = str(value)
        if not value.isascii():
            try:
                value.encode("cp1252")
            except UnicodeEncodeError:
                value = "See workbook for full label"
        if len(value) > limit:
            value = value[: limit - 3] + "..."
        raw = value.encode("cp1252").hex()
        stream.append(
            f"BT /{'B' if bold else 'R'} {size} Tf {color} rg {x} {y} Td <{raw}> Tj ET".encode()
        )

    def start(label, subtitle):
        stream.clear()
        box(0, 715, 595, 127, navy)
        box(0, 710, 595, 5, teal)
        text(36, 809, "NETARCHITECT AI     /     PRIVATE ENGINEERING REVIEW", 9, white, True)
        text(36, 766, label, 20 if len(label) < 29 else 14, white, True, 38)
        text(36, 735, subtitle, 11, white, False, 58)

    def finish():
        box(36, 53, 523, 1, teal)
        text(36, 31, f"Community {__version__}    /    {ref}    /    {record['status']}", 9)
        text(504, 31, f"Page {pdf.pages['Count'] + 1}", 9)
        content = pydyf.Stream(list(stream), compress=True)
        pdf.add_object(content)
        pdf.add_page(
            pydyf.Dictionary(
                {
                    "Type": "/Page",
                    "Parent": pdf.pages.reference,
                    "MediaBox": pydyf.Array([0, 0, 595, 842]),
                    "Contents": content.reference,
                    "Resources": pydyf.Dictionary({"Font": fonts}),
                }
            )
        )

    stream = []
    start(record["payload"]["name"], record["payload"]["customer"])
    for k, (title, val) in enumerate(
        [
            ("Today", summary["devices"]),
            ("Forecast", summary["forecast"]),
            ("Switches", summary["switches"]),
            ("Access points", summary["aps"]),
        ]
    ):
        x = 36 + 132 * k
        box(x, 621, 125, 64, pale)
        text(x + 11, 664, title, 9, teal, True)
        text(x + 11, 635, f"{val:,}", 19, navy, True)
    text(36, 586, "Site schedule", 15, navy, True)
    for j, (x, title) in enumerate(
        zip([42, 84, 282, 403, 486], ["ID", "Office", "IPv4 block", "VLANs", "APs"])
    ):
        text(x, 559, title, 9, teal, True)
    for j, site in enumerate(plan["sites"]):
        y = 532 - j * 24
        if j % 2 == 0:
            box(36, y - 8, 523, 23, pale)
        for x, v, lim in zip(
            [42, 84, 282, 403, 486],
            [f"S{j + 1}", site["name"], site["block"], len(site["allocations"]), site["hardware"]["aps"]],
            [4, 20, 20, 5, 5],
        ):
            text(x, y, v, 9, limit=lim)
    if len(plan["sites"]) <= 7:
        y = 535 - len(plan["sites"]) * 24 - 34
        text(36, y, "Design review", 14, navy, True)
        summary_lines = [
            ("IPv4 plan", record["payload"]["block"]),
            ("Layout", plan["architecture"]),
            ("Review", f"{len(plan['audit'])} checks, {len(plan['errors'])} blocking findings"),
        ]
        if plan.get("simulation"):
            summary_lines.append(
                (
                    "Virtual model",
                    str(plan["simulation"]["counts"].get("Pass", 0))
                    + " model passes. Packet tests are separate.",
                )
            )
        for i, (label, value) in enumerate(summary_lines):
            text(40, y - 26 - 18 * i, label, 9, teal, True)
            text(146, y - 26 - 18 * i, value, 9, navy, limit=62)
    text(36, 215, "Equipment estimate", 11, teal, True)
    text(36, 184, f"SGD {summary['cost']:,.2f}", 20, navy, True)
    text(36, 160, "Confirm prices, licences, optics, cabling and services before purchase.", 10)
    text(
        36,
        120,
        f"{len(plan['errors'])} blockers   /   {len(plan['warnings'])} review items",
        13,
        red if plan["errors"] else teal,
        True,
    )
    text(
        36,
        96,
        "See the workbook for findings. Field evidence and change approval are separate.",
        10,
        limit=90,
    )
    finish()
    for s in plan["sites"]:
        rows = s["allocations"]
        for offset in range(0, len(rows), 19):
            start(f"Site {s['index']} / LAN plan", s["name"])
            text(
                36,
                668,
                f"{s['block']}    /    {s['hardware']['count']} access switches    /    {s['hardware']['aps']} access points",
                12,
                teal,
                True,
            )
            xcols = [42, 110, 292, 421]
            for x, v in zip(xcols, ["VLAN", "Department", "IPv4 subnet", "Gateway"]):
                text(x, 633, v, 9, teal, True)
            for i, row in enumerate(rows[offset : offset + 19]):
                y = 605 - i * 26
                if i % 2 == 0:
                    box(36, y - 9, 523, 24, pale)
                for x, v in zip(
                    xcols, [row["vlan"], row["department"], row["subnet"], row["first_usable"]]
                ):
                    text(x, y, v, 9, limit=19)
            text(
                36, 85, "Use the workbook for full labels, DHCP boundaries and IPv6 allocations.", 9, teal
            )
            finish()
    out = BytesIO()
    pdf.write(out)
    return out.getvalue()
