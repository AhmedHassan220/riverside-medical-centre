"""Real-browser end-to-end smoke test for Riverside's localhost demo.

Requires playwright Python package and a compatible Chromium/Brave browser.
Optionally set RIVERSIDE_BROWSER_BIN to your browser executable path.

Only synthetic records are created, in an isolated temporary SQLite database.
No user credentials or patient information leave the local machine.
"""
from __future__ import annotations

from datetime import timedelta
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from riverside.appointments import clinic_now
from riverside.auth import create_user
from riverside.db import initialize
from riverside.repository import Repository

ROOT = Path(__file__).resolve().parents[1]


def next_weekday():
    day = clinic_now().date() + timedelta(days=3)
    while day.weekday() > 4:
        day += timedelta(days=1)
    return day


def free_port():
    with socket.socket() as address:
        address.bind(("127.0.0.1", 0))
        return address.getsockname()[1]


def run():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise SystemExit("Install browser test dependency: python -m pip install playwright") from exc

    with TemporaryDirectory(prefix="riverside_browser_phase5_") as temp:
        path = Path(temp) / "browser.sqlite3"
        initialize(path)
        admin_password = "SyntheticAdminPassword2026"
        reception_password = "SyntheticReceptionPassword2026"
        create_user(path, "phase5_admin", admin_password, "admin")
        create_user(path, "phase5_reception", reception_password, "receptionist")
        repo = Repository(path)
        p = repo.insert("patients", {
            "patient_code": "TEST-P1", "first_name": "Alex", "last_name": "Sample",
            "email": "alex@example.test", "phone": "0200001234",
            "date_of_birth": "1990-01-01",
        })
        staff = repo.insert("professionals", {
            "staff_code": "TEST-DR1", "full_name": "Morgan Demo", "role": "GP",
            "specialism": "Family medicine",
        })
        service = repo.insert("services", {
            "service_code": "TEST-S1", "name": "Standard visit",
            "duration_minutes": 30,
        })
        port = free_port()
        url = f"http://127.0.0.1:{port}"
        webcmd = (
            "import sys,uvicorn;"
            "from riverside.web import create_app;"
            "uvicorn.run(create_app(sys.argv[1],secret_key='browser-check-secret'),"
            "host='127.0.0.1',port=int(sys.argv[2]),log_level='error')"
        )
        server = subprocess.Popen(
            [sys.executable, "-c", webcmd, str(path), str(port)],
            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        steps = []
        try:
            with sync_playwright() as pw:
                browser_path = os.environ.get("RIVERSIDE_BROWSER_BIN")
                args = ["--no-sandbox", "--disable-gpu"]
                browser = pw.chromium.launch(
                    executable_path=browser_path or None,
                    headless=True, args=args,
                )
                try:
                    page = browser.new_page(viewport={"width": 1440, "height": 900})
                    for attempt in range(50):
                        try:
                            page.goto(url + "/login", timeout=1500)
                            break
                        except Exception:
                            if server.poll() is not None:
                                raise RuntimeError("Local browser test server exited")
                            time.sleep(0.15)
                    else:
                        raise RuntimeError("Local browser test server was not ready")

                    assert page.locator("h1").inner_text().startswith("Riverside")
                    steps.append("GET /login renders in Chromium/Brave")

                    page.locator("#username").fill("phase5_admin")
                    page.locator("#password").fill(admin_password)
                    page.get_by_role("button", name="Sign in").click()
                    page.wait_for_url(url + "/")
                    assert page.get_by_role("heading", name="Clinic dashboard").is_visible()
                    steps.append("Admin authenticates, dashboard renders")

                    page.get_by_role("link", name="Patients").click()
                    assert page.get_by_role("heading", name="Patients", exact=True).is_visible()
                    page.get_by_role("link", name="Add record").click()
                    assert page.locator('form input[name="patient_code"]').count() == 1
                    page.locator('input[name="patient_code"]').fill("TEST-P2")
                    page.locator('input[name="first_name"]').fill("Jordan")
                    page.locator('input[name="last_name"]').fill("Example")
                    page.locator('input[name="email"]').fill("jordan@example.test")
                    page.locator('input[name="phone"]').fill("0200005678")
                    page.locator('input[name="date_of_birth"]').fill("1995-06-15")
                    page.get_by_role("button", name="Create record").click()
                    page.wait_for_url("**/records/patients?message=*")
                    assert page.get_by_text("Jordan", exact=True).is_visible()
                    added = repo.list("patients", "TEST-P2")
                    assert len(added) == 1
                    steps.append("Patient form creates a persisted, visible record")

                    date = next_weekday()
                    beginning = f"{date.isoformat()}T10:00"
                    page.goto(url + "/availability")
                    page.locator('input[name="date"]').fill(date.isoformat())
                    page.locator('select[name="professional"]').select_option(str(staff))
                    page.locator('select[name="service"]').select_option(str(service))
                    page.get_by_role("button", name="Find available slots").click()
                    assert page.get_by_role("heading", name="Available start times").is_visible()
                    assert beginning.replace("T", " · ") in page.locator("body").inner_text()
                    steps.append("Availability renders valid future slots")

                    page.goto(url + "/records/appointments/new")
                    page.locator('select[name="patient_id"]').select_option(str(p))
                    page.locator('select[name="professional_id"]').select_option(str(staff))
                    page.locator('select[name="service_id"]').select_option(str(service))
                    page.locator('input[name="start_at"]').fill(beginning)
                    page.get_by_role("button", name="Create record").click()
                    page.wait_for_url("**/records/appointments?message=*")
                    assert page.get_by_text("Alex Sample", exact=True).is_visible()
                    steps.append("Browser booking writes appointment using Phase 3 rules")

                    page.goto(url + "/reports")
                    assert page.get_by_role("heading", name="Operational reports").is_visible()
                    assert "Standard visit" in page.locator("body").inner_text()
                    page.goto(url + "/audit")
                    assert page.get_by_role("heading", name="Audit trail").is_visible()
                    steps.append("Reports and administrator-only audit pages render")

                    page.get_by_role("button", name="Sign out").click()
                    page.wait_for_url(url + "/login")
                    page.locator("#username").fill("phase5_reception")
                    page.locator("#password").fill(reception_password)
                    page.get_by_role("button", name="Sign in").click()
                    page.wait_for_url(url + "/")
                    page.goto(url + "/records/patients")
                    assert page.get_by_role("heading", name="Patients", exact=True).is_visible()
                    page.goto(url + "/audit")
                    assert page.locator("body").inner_text().startswith("Administrator access required")
                    assert page.url.endswith("/audit")
                    page.goto(url + "/records/professionals")
                    assert page.locator("body").inner_text().startswith("Administrator access required")
                    steps.append("Receptionist access restricted from admin-only pages")

                    mobile = browser.new_page(viewport={"width": 390, "height": 844})
                    mobile.goto(url + "/login")
                    assert mobile.get_by_role("heading", name="Riverside Medical Centre").is_visible()
                    steps.append("Mobile-size login viewport renders")
                finally:
                    browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

        for index, step in enumerate(steps, 1):
            print(f"{index}. PASS — {step}")
        assert len(steps) >= 8
        print(f"Browser smoke result: {len(steps)} complete workflow checks passed")


if __name__ == "__main__":
    run()