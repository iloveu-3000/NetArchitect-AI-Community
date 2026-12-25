import json
import zipfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

Path("artifacts").mkdir(exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page(viewport={"width": 1380, "height": 940}, accept_downloads=True)
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def click(name):
        page.get_by_role("button", name=name, exact=True).first.click()

    try:
        page.on("dialog", lambda d: d.accept())
        page.goto("http://127.0.0.1:8060/")
        page.get_by_role("heading", name="Plan a new office network").wait_for()
        page.evaluate("document.fonts.ready")
        page.screenshot(path="artifacts/start.png")
        click("Guided setup")
        for key, value in [
            ("Company name", "West Office"),
            ("Design name", "Pilot office"),
            ("Private network", "10.71.0.0/16"),
            ("Approved DNS server", "10.71.255.1"),
        ]:
            page.get_by_label(key, exact=True).fill(value)
        click("Next · devices")
        page.get_by_label("Department name").fill("Sales")
        page.get_by_label("Wired computers").fill("25")
        page.get_by_label("IP phone count").fill("25")
        page.get_by_label("Printer count").fill("2")
        click("Review inventory")
        page.get_by_label("I checked all sites").check()
        click("Calculate design")
        expect(page.locator(".estats")).to_contain_text("52")
        click("New project")
        click("Switch to dark mode")
        click("Explore 100 examples")
        page.get_by_role("combobox", name="Office type").select_option(label="Campus")
        page.get_by_role("combobox", name="Example plan").select_option("98")
        page.screenshot(path="artifacts/dark.png")
        click("Open example")
        expect(page.get_by_label("Company", exact=True)).to_have_value("Fictional Campus 98")
        click("New project")
        click("Switch to light mode")
        with page.expect_download() as d:
            page.get_by_text("Example CSV", exact=True).click()
        assert d.value.path().read_text(encoding="utf8") == Path(
            "examples/office-inventory.csv"
        ).read_text(encoding="utf8")
        page.get_by_label("Choose inventory CSV").set_input_files("examples/office-inventory.csv")
        page.get_by_label("Company", exact=True).fill("Meridian Freight")
        page.get_by_label("Project name").fill("Singapore offices")
        page.get_by_label("Private IPv4 block").fill("10.42.0.0/16")
        page.get_by_label("DNS servers ·").fill("10.42.255.53")
        page.get_by_label("Unavailable VLANs").fill("15 34 80")
        page.get_by_label("Occupied subnets").fill("10.42.150.0/24")
        page.get_by_label("I checked all sites").check()
        click("Calculate design")
        click("Checks")
        expect(page.get_by_text("25 of 25", exact=False)).to_be_visible()
        print(page.locator(".estats").inner_text())
        page.screenshot(path="artifacts/design.png")
        click("Addressing")
        expect(page.get_by_text("10.42.0.5", exact=False).first).to_be_visible()
        click("Review & export")
        for name in ("Download draft ZIP", "Customer proposal"):
            with page.expect_download() as f:
                click(name)
            with zipfile.ZipFile(f.value.path()) as z:
                print(name, len(z.namelist()))
                assert z.testzip() is None
                if name.startswith("Download"):
                    assert "design-checks.csv" in z.namelist()
                    assert json.loads(z.read("project.json"))["sites"][0]["avoid_vlans"] == [15, 34, 80]
                else:
                    assert z.namelist() == ["proposal.html"]
                    text = z.read("proposal.html").decode()
                    assert "10.42." not in text and "5,380" not in text and "Quantities only" in text
        click("New project")
        click("Load example")
        click("Read brief locally")
        page.get_by_label("I checked all sites").check()
        click("Calculate design")
        click("Checks")
        click("New project")
        page.get_by_label("Choose project.json").set_input_files("examples/paired-office.json")
        page.get_by_label("I checked all sites").check()
        click("Calculate design")
        expect(page.get_by_text("IPv4 gateway failover", exact=True)).to_be_visible()
        print("HA", page.locator(".estats").inner_text())
        click("Checks")
        expect(page.get_by_text("28 of 28", exact=False)).to_be_visible()
        for tab, term in [
            ("Equipment", "C9200L-48P-4G"),
            ("WAN & policy", "crosslink"),
            ("Drafts", "S1-R2.cfg"),
            ("Device check", "Check a gateway snapshot"),
            ("Rack & cables", "estimated AP cable"),
        ]:
            click(tab)
            expect(page.get_by_text(term, exact=False).first).to_be_visible()
        click("Wi-Fi")
        click("Suggest an AP move")
        expect(page.get_by_text("moves ·", exact=False).first).to_be_visible(timeout=15000)
        page.get_by_label("Coverage map").select_option("sinr")
        page.get_by_text("20 MHz channel plan", exact=False).first.click()
        page.get_by_label("Coverage map").evaluate("e => e.scrollIntoView({block:'start'})")
        page.screenshot(path="artifacts/coverage.png")
        click("Field review")
        with page.expect_download() as f:
            click("Download field checklist")
        data = json.loads(f.value.path().read_bytes())
        page.get_by_label("Check completed JSON").set_input_files(
            {"name": "field.json", "mimeType": "application/json", "buffer": json.dumps(data).encode()}
        )
        expect(page.get_by_role("heading", name="Follow up")).to_be_visible()
        print("Pending correctly flagged")
        click("Review & export")
        with page.expect_download() as f:
            click("Download draft ZIP")
        with zipfile.ZipFile(f.value.path()) as z:
            print("paired engineering files", len(z.namelist()))
            assert json.loads(z.read("field-evidence.json")) == data and {
                "ipv6.csv",
                "gateways.csv",
                "channels.csv",
                "drafts/S1-R2.cfg",
            } <= set(z.namelist())
        click("Design")
        click("Addressing")
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        print("phone width", page.evaluate("document.documentElement.scrollWidth"))
        page.set_viewport_size({"width": 1380, "height": 940})
        click("New project")
        page.get_by_label("Choose project.json").set_input_files("examples/campus.json")
        expect(page.get_by_label("Switching architecture")).to_have_value("campus")
        page.get_by_text("Hardware catalogue ·", exact=False).click()
        page.get_by_label("Find hardware").fill("9500")
        expect(page.get_by_role("link", name="C9500-48Y4C")).to_be_visible()
        page.get_by_label("I checked all sites").check()
        click("Calculate design")
        click("Virtual lab")
        expect(page.get_by_text("Model checks complete", exact=False).first).to_be_visible()
        with page.expect_download() as report:
            click("Save validation report")
        model = json.loads(report.value.path().read_bytes())
        assert model["counts"]["Pass"] > 15 and not model["blockers"] and not model["imported_lab"]
        page.get_by_label("Import router lab report").set_input_files(
            dict(name="lab.json", mimeType="application/json", buffer=b"{}")
        )
        expect(page.get_by_text("Choose the report for this design", exact=False)).to_be_visible()
        click("Topology")
        expect(page.get_by_role("heading", name="LAN link schedule")).to_be_visible()
        import xml.etree.ElementTree as ET

        page.get_by_label("Failure scenario").select_option(label="Device C1 offline")
        expect(page.locator(".routebar")).to_contain_text("R2")
        page.get_by_label("VLAN membership").select_option(index=1)
        for label in ("Save SVG", "Save draw.io"):
            with page.expect_download() as image:
                click(label)
            root = ET.parse(image.value.path()).getroot()
            assert (
                root.tag.endswith("svg")
                if "SVG" in label
                else root.tag == "mxfile" and len(root.findall(".//mxCell")) > 8
            )
        page.locator(".topology").screenshot(path="artifacts/topology.png")
        click("Reset diagram")
        click("Compare")
        click("Compare architectures")
        expect(page.get_by_text("Suggested layout", exact=False)).to_be_visible()
        with page.expect_download() as template:
            click("Download supplier request")
        assert "Installation and cabling" in template.value.path().read_text(encoding="utf-8-sig")
        click("Field review")
        with page.expect_download() as evidence:
            click("Download field checklist")
        campus_form = json.loads(evidence.value.path().read_bytes())
        assert len(campus_form["hardware"]) == 8
        page.get_by_label("Check completed JSON").set_input_files(
            {
                "name": "campus.json",
                "mimeType": "application/json",
                "buffer": json.dumps(campus_form).encode(),
            }
        )
        expect(page.get_by_text("8 other equipment groups", exact=False)).to_be_visible()
        expect(page.get_by_text("S1-core", exact=False).first).to_be_visible()
        print("Campus", page.locator(".estats").inner_text())
        print("errors", errors)
        assert not errors
    except Exception as e:
        print(str(e)[:360], errors, page.locator("body").inner_text()[:620])
        raise
    finally:
        b.close()
