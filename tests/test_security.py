"""Phase 5 security and permission regression checks.

A localhost-only educational app is not a clinical security assessment.
These tests focus on repeatable boundary checks.
"""
from __future__ import annotations

from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient

from riverside.auth import create_user
from riverside.db import initialize, unit_of_work
from riverside.repository import Repository
from riverside.web import create_app


class SecurityTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="riverside_security_")
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.sqlite3"
        initialize(self.path)
        create_user(self.path, "owner", "OwnerPasswordSecure2026", "admin")
        create_user(self.path, "desk", "DeskPasswordSecure2026", "receptionist")
        self.app = create_app(self.path, secret_key="phase5_test_secret")
        self.admin = TestClient(self.app)
        self.desk = TestClient(self.app)
        self.repo = Repository(self.path)

    @staticmethod
    def token(client):
        p = client.get("/login")
        m = re.search(r'name="_csrf" value="([^"]+)"', p.text)
        return m.group(1)

    def authenticate(self, client, username, password):
        token = self.token(client)
        result = client.post("/login", data={
            "_csrf": token, "username": username, "password": password,
        }, follow_redirects=False)
        self.assertEqual(result.status_code, 303)
        return re.search(
            r'name="_csrf" value="([^"]+)"', client.get("/").text
        ).group(1)

    def test_authentication_requires_valid_session(self):
        for url in ("/", "/reports", "/audit", "/availability",
                    "/records/patients", "/records/services/new"):
            with self.subTest(url=url):
                response = self.admin.get(url, follow_redirects=False)
                self.assertEqual(response.status_code, 303)
                self.assertEqual(response.headers.get("location"), "/login")

    def test_tampered_session_is_rejected(self):
        self.authenticate(self.admin, "owner", "OwnerPasswordSecure2026")
        self.admin.cookies.set("session", "forged-session")
        response = self.admin.get("/", follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/login")

    def test_disabled_account_loses_existing_session(self):
        self.authenticate(self.desk, "desk", "DeskPasswordSecure2026")
        with unit_of_work(self.path) as con:
            con.execute("UPDATE users SET active=0 WHERE username=?", ("desk",))
        response = self.desk.get("/records/patients", follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/login")

    def test_role_limits_get_and_post(self):
        token = self.authenticate(self.desk, "desk", "DeskPasswordSecure2026")
        for url in ("/audit", "/records/services", "/records/professionals/new",
                    "/records/services/1/delete"):
            with self.subTest(url=url):
                self.assertEqual(self.desk.get(url).status_code, 403)
        response = self.desk.post("/records/services/new", data={
            "_csrf": token, "service_code": "SV-BAD",
            "name": "Unauthorized", "duration_minutes": 30,
        })
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.repo.list("services"), [])

    def test_post_requires_csrf(self):
        self.authenticate(self.admin, "owner", "OwnerPasswordSecure2026")
        details = {
            "patient_code": "P-X", "first_name": "Taylor", "last_name": "Sample",
            "email": "taylor@example.test", "phone": "0200000001",
            "date_of_birth": "1990-01-01",
        }
        for token in (None, "invalid", ""):
            with self.subTest(token=token):
                form = dict(details)
                if token is not None:
                    form["_csrf"] = token
                response = self.admin.post("/records/patients/new", data=form)
                self.assertEqual(response.status_code, 400)
        self.assertEqual(self.repo.list("patients"), [])

    def test_login_csrf_and_request_type(self):
        response = self.admin.post("/login", json={"username": "owner", "password": "x"})
        self.assertEqual(response.status_code, 400)
        response = self.admin.post("/login", data={"username": "owner", "password": "x"})
        self.assertEqual(response.status_code, 400)

    def test_login_failed_attempts_are_throttled(self):
        for _ in range(8):
            token = self.token(self.admin)
            response = self.admin.post("/login", data={
                "_csrf": token, "username": "notfound", "password": "invalid",
            })
            self.assertEqual(response.status_code, 401)
        token = self.token(self.admin)
        response = self.admin.post("/login", data={
            "_csrf": token, "username": "owner", "password": "OwnerPasswordSecure2026",
        })
        self.assertEqual(response.status_code, 429)

    def test_long_form_rejected(self):
        token = self.authenticate(self.admin, "owner", "OwnerPasswordSecure2026")
        result = self.admin.post("/records/patients/new", data={
            "_csrf": token, "patient_code": "P-XX",
            "first_name": "x" * 20_000, "last_name": "Brook",
        })
        self.assertEqual(result.status_code, 400)
        self.assertEqual(self.repo.list("patients"), [])

    def test_no_xss_from_query_parameters(self):
        self.authenticate(self.admin, "owner", "OwnerPasswordSecure2026")
        attack = '<script>alert("x")</script>'
        response = self.admin.get("/records/patients", params={"message": attack})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(attack, response.text)
        self.assertIn("&lt;script&gt;", response.text)
        self.assertIn("script-src 'none'", response.headers["content-security-policy"])

    def test_security_headers_present(self):
        for path in ("/login", "/static/app.css"):
            with self.subTest(path=path):
                response = self.admin.get(path)
                self.assertEqual(response.headers["x-frame-options"], "DENY")
                self.assertEqual(response.headers["x-content-type-options"], "nosniff")
                self.assertEqual(response.headers["referrer-policy"], "no-referrer")
                self.assertEqual(response.headers["cache-control"], "no-store")

    def test_inactive_user_cannot_log_in(self):
        with unit_of_work(self.path) as con:
            con.execute("UPDATE users SET active=0 WHERE username=?", ("desk",))
        response = self.desk.post("/login", data={
            "_csrf": self.token(self.desk), "username": "desk",
            "password": "DeskPasswordSecure2026",
        })
        self.assertEqual(response.status_code, 401)

    def test_missing_record_and_unsupported_delete_routes(self):
        self.authenticate(self.admin, "owner", "OwnerPasswordSecure2026")
        self.assertEqual(self.admin.get("/records/patients/99999/edit").status_code, 404)
        self.assertEqual(self.admin.get("/records/appointments/1/delete").status_code, 404)
        self.assertEqual(self.admin.get("/records/appointment_records/1/delete").status_code, 404)


if __name__ == "__main__":
    unittest.main()
