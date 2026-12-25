"""Exercise an isolated team workspace with temporary accounts and no external services."""

import json
import os
import secrets
import socket
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import uvicorn
from playwright.sync_api import expect, sync_playwright

from enterprise import members, server, storage
from planner import control


def run():
    with TemporaryDirectory() as folder, socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        with patch.dict(
            os.environ, {"NA_PROJECT_ACL": "1", "NA_PORT": str(port), "NA_ENABLE_GEMINI": "0"}
        ):
            file = Path(folder) / "temporary.sqlite3"
            app = server.create_app(file)
            db = storage.connect(file)
            passwords = {account: secrets.token_urlsafe(24) for account in ["designer", "checker"]}
            for account, secret in passwords.items():
                control.register(db, account, "engineer" if account == "designer" else "reviewer", secret)
            service = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
            thread = threading.Thread(target=service.run, kwargs={"sockets": [listener]}, daemon=True)
            thread.start()
            try:
                for _ in range(200):
                    if service.started:
                        break
                    time.sleep(0.05)
                assert service.started
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(headless=True)
                    page = browser.new_page(accept_downloads=True)
                    page.set_default_timeout(10000)
                    errors = []
                    page.on("pageerror", lambda exc: errors.append(str(exc)))
                    page.goto(f"http://127.0.0.1:{port}")

                    def click(name):
                        page.get_by_role("button", name=name, exact=True).first.click()

                    def login(account):
                        click("Team sign in")
                        dialog = page.get_by_role("dialog")
                        dialog.get_by_label("Username").fill(account)
                        dialog.get_by_label("Passphrase").fill(passwords[account])
                        dialog.get_by_role("button", name="Sign in", exact=True).click()
                        expect(dialog.get_by_text("Assigned projects", exact=False)).to_be_visible()

                    login("designer")
                    click("Continue")
                    page.get_by_label("Choose project.json").set_input_files("examples/campus.json")
                    page.get_by_label("I checked all sites").check()
                    click("Calculate design")
                    click("Review & export")
                    click("Save revision")
                    expect(page.get_by_text("Pilot review · saved revision")).to_be_visible()
                    page.get_by_label("Review note", exact=False).fill(
                        "Fixture submitted for independent review."
                    )
                    click("Submit for review")
                    expect(page.get_by_text("Project 1 · R1 · IN REVIEW")).to_be_visible()
                    click("designer · Projects")
                    click("Sign out and clear")
                    login("checker")
                    expect(page.locator(".elist")).to_have_count(0)
                    click("Continue")
                    members.manage(db, "grant", 1, "checker")
                    click("checker · Projects")
                    page.locator(".elist").first.click()
                    page.get_by_label("Review note", exact=False).fill("Fixture checked for the test.")
                    click("Approve design")
                    expect(page.get_by_text("Project 1 · R1 · APPROVED")).to_be_visible()
                    with page.expect_download() as form:
                        click("Download field checklist")
                    page.get_by_label("Check completed JSON").set_input_files(
                        {
                            "name": "evidence.json",
                            "mimeType": "application/json",
                            "buffer": form.value.path().read_bytes(),
                        }
                    )
                    expect(page.get_by_text("Independent approval recorded", exact=False)).to_be_visible()
                    with page.expect_download() as result:
                        click("Save pilot report")
                    report = json.loads(result.value.path().read_bytes())
                    assert report["current"] and report["independently_approved"] and not report["offer"]
                    assert report["status"] == "Follow up" and report["issues"] and not errors
                    browser.close()
                    print(
                        "PASS isolated team browser test. Incomplete evidence still requires follow-up after approval."
                    )
            finally:
                service.should_exit = True
                thread.join(10)
                db.dispose()


if __name__ == "__main__":
    run()
