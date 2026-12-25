from io import BytesIO
from zipfile import ZipFile

from openpyxl import load_workbook

from enterprise import planning, reports, scenarios
from enterprise.handover import handover


def test_workbook_and_report():
    doc = scenarios.build(97)
    design = planning.plan_project(doc)
    item = dict(
        project_id=0, number=0, status="DRAFT", output=design, payload=doc.model_dump(), events=[]
    )
    with ZipFile(BytesIO(handover(item))) as package:
        pdf = package.read("design-review.pdf")
        assert pdf.startswith(b"%PDF") and pdf.count(b"/Type /Page") >= len(doc.sites) + 1
        assert package.read("engineering.xlsx").startswith(b"PK")
    item["payload"]["customer"] = "=1+2"
    book = load_workbook(BytesIO(reports.workbook(item)))
    assert book["Overview"]["B3"].data_type == "s"
    assert sum(c.value for c in book["Equipment"]["E"][1:]) == design["summary"]["cost"]
    assert all(c.data_type != "f" for sheet in book for row in sheet for c in row)
