"""Phase 4 HTTP integration tests against a fresh synthetic SQLite database."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient

from riverside.auth import create_user
from riverside.db import connect, initialize
from riverside.repository import Repository
from riverside.web import create_app


class BrowserWorkflowTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="riverside_browser_test_")
        self.addCleanup(temporary.cleanup)
        self.db = Path(temporary.name) / "test.sqlite3"
        initialize(self.db)
        create_user(self.db, "administrator", "TestAdminPassword2026", "admin")
        create_user(self.db, "reception", "TestReceptionPassword2026", "receptionist")
        self.now = datetime(2030, 1, 7, 8)
        app = create_app(self.db, secret_key="test-session-key", clock=lambda: self.now)
        self.admin = TestClient(app)
        self.reception = TestClient(app)
        self.repo = Repository(self.db)
        self.patient = self.repo.insert(
            "patients",
            {"patient_code": "T-P1", "first_name": "Ava", "last_name": "Sample",
             "email": "ava@example.test", "phone": "0200000101",
             "date_of_birth": "1990-01-01"},
        )
        self.patient2 = self.repo.insert(
            "patients",
            {"patient_code": "T-P2", "first_name": "Noah", "last_name": "Example",
             "email": "noah@example.test", "phone": "0200000102",
             "date_of_birth": "1980-01-01"},
        )
        self.staff = self.repo.insert(
            "professionals",
            {"staff_code": "T-DR1", "full_name": "Dr Reed", "role": "GP",
             "specialism": "General"},
        )
        self.staff2 = self.repo.insert(
            "professionals",
            {"staff_code": "T-DR2", "full_name": "Dr Lee", "role": "GP",
             "specialism": "General"},
        )
        self.service = self.repo.insert(
            "services",
            {"service_code": "T-S1", "name": "Routine visit",
             "duration_minutes": 30},
        )

    def csrf(self, client):
        page = client.get("/login" if not client.cookies.get("session") else "/")
        self.assertEqual(page.status_code, 200, page.text[:400])
        found = re.search(r'name="_csrf" value="([^"]+)"', page.text)
        self.assertIsNotNone(found, "Expected anti-CSRF token in login/dashboard form")
        return found.group(1)

    def sign_in(self, client, role="administrator", password=None):
        if password is None:
            password = {
                "administrator": "TestAdminPassword2026",
                "reception": "TestReceptionPassword2026",
            }[role]
        token = self.csrf(client)
        response = client.post(
            "/login", data={"username": role, "password": password, "_csrf": token},
            follow_redirects=False,
        )
        return response

    def admin_login(self):
        result = self.sign_in(self.admin)
        self.assertEqual(result.status_code, 303, result.text[:500])
        self.assertEqual(result.headers["location"], "/")
        return self.csrf(self.admin)

    def receptionist_login(self):
        result = self.sign_in(self.reception, "reception")
        self.assertEqual(result.status_code, 303, result.text[:500])
        return self.csrf(self.reception)

    def test_protected_routes_redirect_without_login(self):
        for path in ("/", "/records/patients", "/records/appointments",
                     "/availability", "/reports", "/audit"):
            with self.subTest(path=path):
                r = self.admin.get(path, follow_redirects=False)
                self.assertEqual(r.status_code, 303)
                self.assertEqual(r.headers["location"], "/login")

    def test_login_dashboard_and_session_cookies(self):
        r = self.admin.get("/login")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Riverside", r.text)
        self.admin_login()
        home = self.admin.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn("Clinic dashboard", home.text)
        self.assertIn("Registered patients", home.text)
        self.assertIn("Dr Reed", self.admin.get("/records/professionals").text)
        self.assertEqual(home.headers["x-frame-options"], "DENY")
        self.assertIn("no-store", home.headers["cache-control"])
        self.assertIn("script-src 'none'", home.headers["content-security-policy"])

    def test_invalid_password_and_login_csrf(self):
        bad = self.sign_in(self.admin, password="wrong")
        self.assertEqual(bad.status_code, 401)
        self.assertIn("Invalid username or password", bad.text)
        missing = self.admin.post("/login", data={"username": "administrator", "password": "x"})
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(self.sign_in(self.admin).status_code, 303)

    def test_admin_receptionist_permissions(self):
        self.admin_login()
        self.receptionist_login()
        for url in (
            "/records/services", "/records/professionals",
            "/records/services/new", "/audit",
        ):
            with self.subTest(url=url):
                self.assertEqual(self.reception.get(url).status_code, 403)
        self.assertEqual(self.reception.get("/records/patients").status_code, 200)
        self.assertEqual(self.reception.get("/records/appointments/new").status_code, 200)
        self.assertEqual(self.reception.get("/reports").status_code, 200)
        self.assertEqual(self.admin.get("/audit").status_code, 200)
        token = self.csrf(self.reception)
        bad = self.reception.post(
            "/records/services/new",
            data={"_csrf": token, "service_code": "BAD", "name": "Forbidden",
                  "duration_minutes": "30"},
        )
        self.assertEqual(bad.status_code, 403)
        self.assertEqual(self.repo.list("services", search="BAD"), [])

    def test_post_requires_csrf_and_rejects_unexpected_fields(self):
        self.admin_login()
        bad = self.admin.post(
            "/records/patients/new",
            data={"patient_code": "T-X", "first_name": "Test", "last_name": "Item",
                  "email": "test@example.test", "phone": "0200000111",
                  "date_of_birth": "1980-01-01"},
        )
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(self.repo.list("patients", search="T-X"), [])
        token = self.csrf(self.admin)
        r = self.admin.post(
            "/records/patients/new",
            data={"_csrf": token, "patient_code": "T-X",
                  "first_name": "Test", "last_name": "Item",
                  "email": "test@example.test", "phone": "0200000111",
                  "date_of_birth": "1980-01-01", "id": "1"},
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("Unexpected form field", r.text)

    def test_patient_crud_and_validation(self):
        token = self.admin_login()
        create = self.admin.post(
            "/records/patients/new",
            data={"_csrf": token, "patient_code": "T-P3",
                  "first_name": "Taylor", "last_name": "Brook",
                  "email": "taylor@example.test", "phone": "0200000111",
                  "date_of_birth": "1991-02-03", "active": "1"},
            follow_redirects=False,
        )
        self.assertEqual(create.status_code, 303, create.text[:500])
        saved = self.repo.list("patients", search="T-P3")
        self.assertEqual(len(saved), 1)
        pid = saved[0]["id"]
        form = self.admin.get(f"/records/patients/{pid}/edit")
        self.assertEqual(form.status_code, 200)
        update = self.admin.post(
            f"/records/patients/{pid}/edit",
            data={"_csrf": token, "patient_code": "T-P3",
                  "first_name": "Taylor", "last_name": "Brook",
                  "email": "taylor@example.test", "phone": "0200000222",
                  "date_of_birth": "1991-02-03", "active": "0"},
            follow_redirects=False,
        )
        self.assertEqual(update.status_code, 303, update.text[:500])
        self.assertEqual(self.repo.get("patients", pid)["active"], 0)
        self.assertEqual(self.repo.get("patients", pid)["phone"], "0200000222")
        confirm = self.admin.get(f"/records/patients/{pid}/delete")
        self.assertEqual(confirm.status_code, 200)
        deleted = self.admin.post(
            f"/records/patients/{pid}/delete",
            data={"_csrf": token}, follow_redirects=False,
        )
        self.assertEqual(deleted.status_code, 303)
        self.assertIsNone(self.repo.get("patients", pid))

    def test_admin_staff_and_services_forms(self):
        token = self.admin_login()
        r = self.admin.post(
            "/records/services/new",
            data={"_csrf": token, "service_code": "T-S2", "name": "Health check",
                  "duration_minutes": "15", "description": "Fictional", "active": "1"},
            follow_redirects=False,
        )
        self.assertEqual(r.status_code, 303, r.text[:800])
        self.assertEqual(len(self.repo.list("services", search="T-S2")), 1)
        r = self.admin.post(
            "/records/professionals/new",
            data={"_csrf": token, "staff_code": "T-DR3", "full_name": "Dr Chen",
                  "role": "GP", "specialism": "General", "active": "1"},
            follow_redirects=False,
        )
        self.assertEqual(r.status_code, 303, r.text[:800])
        self.assertEqual(len(self.repo.list("professionals", search="T-DR3")), 1)

    def test_validations_and_html_escaping(self):
        token = self.admin_login()
        bad = self.admin.post(
            "/records/services/new",
            data={"_csrf": token, "service_code": "T-BAD", "name": "Invalid",
                  "duration_minutes": "20", "description": "", "active": "1"},
        )
        self.assertEqual(bad.status_code, 400)
        self.assertIn("15, 30, or 60", bad.text)
        self.repo.update(
            "patients", self.patient,
            {"first_name": "<script>alert(1)</script>"}
        )
        html = self.admin.get("/records/patients").text
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>alert(1)</script>", html)

    def appointment_form(self, token, start="2030-01-08T10:00", patient=None,
                         professional=None, service=None, status="scheduled"):
        return {
            "_csrf": token,
            "patient_id": str(patient or self.patient),
            "professional_id": str(professional or self.staff),
            "service_id": str(service or self.service),
            "start_at": start,
            "status": status,
        }

    def test_booking_conflict_reschedule_and_cancel(self):
        token = self.admin_login()
        create = self.admin.post(
            "/records/appointments/new",
            data=self.appointment_form(token), follow_redirects=False,
        )
        self.assertEqual(create.status_code, 303, create.text[:700])
        from riverside.appointments import AppointmentService
        service = AppointmentService(self.db, clock=lambda: self.now)
        booked = service.list()
        self.assertEqual(len(booked), 1)
        aid = booked[0]["id"]
        clash = self.admin.post(
            "/records/appointments/new",
            data=self.appointment_form(token, patient=self.patient2,
                                       start="2030-01-08T10:15"),
            follow_redirects=False,
        )
        self.assertEqual(clash.status_code, 400)
        self.assertIn("conflict", clash.text.lower())
        moved = self.admin.post(
            f"/records/appointments/{aid}/edit",
            data=self.appointment_form(token, start="2030-01-08T11:00"),
            follow_redirects=False,
        )
        self.assertEqual(moved.status_code, 303, moved.text[:700])
        self.assertEqual(service.get(aid)["start_at"], "2030-01-08T11:00")
        canceled = self.admin.post(
            f"/records/appointments/{aid}/edit",
            data=self.appointment_form(token, start="2030-01-08T11:00",
                                       status="cancelled"),
            follow_redirects=False,
        )
        self.assertEqual(canceled.status_code, 303, canceled.text[:700])
        self.assertEqual(service.get(aid)["status"], "cancelled")

    def test_disallow_patient_reassignment_and_two_actions(self):
        token = self.admin_login()
        r = self.admin.post(
            "/records/appointments/new", data=self.appointment_form(token),
            follow_redirects=False,
        )
        self.assertEqual(r.status_code, 303)
        from riverside.appointments import AppointmentService
        service = AppointmentService(self.db)
        aid = service.list()[0]["id"]
        r = self.admin.post(
            f"/records/appointments/{aid}/edit",
            data=self.appointment_form(token, patient=self.patient2),
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("reassignment", r.text)
        r = self.admin.post(
            f"/records/appointments/{aid}/edit",
            data=self.appointment_form(token, start="2030-01-08T11:00",
                                       status="cancelled"),
        )
        self.assertEqual(r.status_code, 400)
        self.assertEqual(service.get(aid)["status"], "scheduled")

    def test_completed_outcome_create_and_update(self):
        token = self.admin_login()
        from riverside.appointments import AppointmentService
        service = AppointmentService(self.db, clock=lambda: self.now)
        aid = service.book(self.patient, self.staff, self.service, "2030-01-08T10:00")
        self.now = datetime(2030, 1, 8, 11, 0)
        service.set_status(aid, "completed")
        r = self.admin.get("/records/appointment_records/new")
        self.assertEqual(r.status_code, 200, r.text[:800])
        posted = self.admin.post(
            "/records/appointment_records/new",
            data={"_csrf": token, "appointment_id": str(aid),
                  "outcome": "Attended", "administrative_notes": "Review booked",
                  "follow_up_date": "2030-02-01"},
            follow_redirects=False,
        )
        self.assertEqual(posted.status_code, 303, posted.text[:700])
        record = service.get_outcome(aid)
        self.assertEqual(record["outcome"], "Attended")
        rid = record["id"]
        edited = self.admin.post(
            f"/records/appointment_records/{rid}/edit",
            data={"_csrf": token, "appointment_id": str(aid),
                  "outcome": "Follow-up arranged",
                  "administrative_notes": "", "follow_up_date": "2030-02-01"},
            follow_redirects=False,
        )
        self.assertEqual(edited.status_code, 303, edited.text[:700])
        self.assertEqual(service.get_outcome(aid)["outcome"], "Follow-up arranged")
        duplicate = self.admin.post(
            "/records/appointment_records/new",
            data={"_csrf": token, "appointment_id": str(aid),
                  "outcome": "Duplicate", "administrative_notes": "",
                  "follow_up_date": ""},
        )
        self.assertEqual(duplicate.status_code, 400)

    def test_availability_and_reports_pages(self):
        self.admin_login()
        r = self.admin.get("/availability", params={
            "date": "2030-01-08", "professional": self.staff,
            "service": self.service,
        })
        self.assertEqual(r.status_code, 200, r.text[:800])
        self.assertIn("2030-01-08", r.text)
        self.assertIn("Available start times", r.text)
        err = self.admin.get("/availability", params={
            "date": "broken", "professional": self.staff,
            "service": self.service,
        })
        self.assertEqual(err.status_code, 200)
        self.assertIn("YYYY-MM-DD", err.text)
        reports = self.admin.get("/reports")
        self.assertEqual(reports.status_code, 200, reports.text[:800])
        self.assertIn("Operational reports", reports.text)
        self.assertIn("Routine visit", reports.text)

    def test_logout_csrf_and_session_expiry(self):
        token = self.admin_login()
        self.assertEqual(self.admin.post("/logout", data={}).status_code, 403)
        logout = self.admin.post(
            "/logout", data={"_csrf": token}, follow_redirects=False
        )
        self.assertEqual(logout.status_code, 303)
        self.assertEqual(
            self.admin.get("/", follow_redirects=False).headers["location"], "/login"
        )

    def test_audit_records_actor_and_roles(self):
        token = self.admin_login()
        response = self.admin.post(
            f"/records/patients/{self.patient}/edit",
            data={"_csrf": token, "patient_code": "T-P1",
                  "first_name": "Ava", "last_name": "Sample",
                  "email": "ava@example.test", "phone": "0200000111",
                  "date_of_birth": "1990-01-01", "active": "1"},
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 303)
        audit = self.admin.get("/audit")
        self.assertEqual(audit.status_code, 200)
        self.assertIn("administrator", audit.text)
        self.assertIn("patients", audit.text)

    def test_static_css_and_bad_routes(self):
        self.admin_login()
        css = self.admin.get("/static/app.css")
        self.assertEqual(css.status_code, 200)
        self.assertGreater(len(css.content), 2000)
        self.assertEqual(self.admin.get("/records/not-real").status_code, 404)
        self.assertEqual(self.admin.get("/records/appointments/99999/edit").status_code, 404)


if __name__ == "__main__":
    unittest.main()
