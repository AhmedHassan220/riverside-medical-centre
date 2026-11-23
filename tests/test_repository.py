"""Phase 2 repository and command-line tests; SQLite/stdlib only."""
from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from riverside.db import connect, initialize, unit_of_work
from riverside.repository import Repository

ROOT = Path(__file__).resolve().parents[1]


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="riverside_phase2_")
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "records.sqlite3"
        initialize(self.db)
        self.repo = Repository(self.db)

    def patient(self, code="PAT-001", **changes):
        fields = {
            "patient_code": code, "first_name": "Taylor",
            "last_name": "Brook", "email": "taylor@example.test",
            "phone": "000001", "date_of_birth": "1991-05-10",
        }
        fields.update(changes)
        return self.repo.insert("patients", fields)

    def professional(self, code="STAFF-001"):
        return self.repo.insert(
            "professionals", {
                "staff_code": code, "full_name": "Avery Jones",
                "role": "GP", "specialism": "Family medicine",
            },
        )

    def service(self, code="SERV-001"):
        return self.repo.insert(
            "services", {
                "service_code": code, "name": "Routine consultation",
                "duration_minutes": 30, "description": "General appointment",
            },
        )

    def test_patient_create_and_get(self):
        record_id = self.patient()
        row = self.repo.get("patients", record_id)
        self.assertEqual(row["patient_code"], "PAT-001")
        self.assertEqual(row["active"], 1)

    def test_professional_create_update_delete(self):
        record_id = self.professional()
        self.repo.update("professionals", record_id, {"specialism": "Cardiology"})
        self.assertEqual(
            self.repo.get("professionals", record_id)["specialism"], "Cardiology"
        )
        self.repo.delete("professionals", record_id)
        self.assertIsNone(self.repo.get("professionals", record_id))

    def test_service_create_update_delete(self):
        record_id = self.service()
        self.repo.update("services", record_id, {"duration_minutes": 60, "active": 0})
        self.assertEqual(self.repo.get("services", record_id)["duration_minutes"], 60)
        self.assertEqual(self.repo.get("services", record_id)["active"], 0)
        self.repo.delete("services", record_id)
        self.assertIsNone(self.repo.get("services", record_id))

    def test_patient_search_matches_contact_fields(self):
        self.patient("PAT-111", email="one@example.test")
        self.patient("PAT-222", email="two@example.test")
        matches = self.repo.list("patients", search="two@example")
        self.assertEqual([row["patient_code"] for row in matches], ["PAT-222"])

    def test_search_professional_and_service(self):
        self.professional()
        self.service()
        self.assertEqual(len(self.repo.list("professionals", search="Avery")), 1)
        self.assertEqual(len(self.repo.list("services", search="consultation")), 1)

    def test_list_limit_and_reverse_order(self):
        for idx in range(5):
            self.patient(f"PAT-{idx}")
        self.assertEqual(
            [row["patient_code"] for row in self.repo.list("patients", limit=2)],
            ["PAT-4", "PAT-3"],
        )

    def test_limits_reject_invalid_values(self):
        for value in (0, -1, True, "2", 1.5):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.repo.list("patients", limit=value)
        with self.assertRaises(ValueError):
            self.repo.audit_recent(limit=0)

    def test_protected_fields_rejected(self):
        with self.assertRaises(ValueError):
            self.repo.insert("patients", {"id": 9})
        record_id = self.patient()
        with self.assertRaises(ValueError):
            self.repo.update("patients", record_id, {"registered_on": "2000-01-01"})
        self.assertEqual(self.repo.get("patients", record_id)["patient_code"], "PAT-001")

    def test_invalid_table_identifiers_rejected(self):
        for bad in ("users", "appointments", "audit_log", "patients; DROP TABLE users"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.repo.list(bad)
                with self.assertRaises(ValueError):
                    self.repo.insert(bad, {"x": "y"})

    def test_empty_update_rejected(self):
        record_id = self.patient()
        with self.assertRaises(ValueError):
            self.repo.update("patients", record_id, {})
        with self.assertRaises(ValueError):
            self.repo.insert("patients", {})

    def test_unknown_records_do_not_create_audit(self):
        with self.assertRaises(LookupError):
            self.repo.update("patients", 991, {"first_name": "Missing"})
        with self.assertRaises(LookupError):
            self.repo.delete("patients", 991)
        self.assertEqual(self.repo.audit_recent(), [])

    def test_audit_logs_mutations(self):
        record_id = self.patient()
        self.repo.update("patients", record_id, {"active": 0})
        self.repo.delete("patients", record_id)
        self.assertEqual(
            [row["action"] for row in self.repo.audit_recent()],
            ["delete", "update", "create"],
        )

    def test_duplicate_code_rolls_back_audit(self):
        self.patient()
        with self.assertRaises(sqlite3.IntegrityError):
            self.patient()
        self.assertEqual(len(self.repo.audit_recent()), 1)

    def test_failed_audit_foreign_key_rolls_back_insert(self):
        fields = {
            "patient_code": "PAT-BAD", "first_name": "Test",
            "last_name": "Person", "email": "bad@example.test",
            "phone": "0", "date_of_birth": "1990-01-01",
        }
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.insert("patients", fields, actor_id=987654)
        self.assertEqual(self.repo.list("patients"), [])

    def test_quoted_text_is_not_sql(self):
        name = "O'Neil'); DROP TABLE patients; --"
        record_id = self.patient(first_name=name)
        self.assertEqual(self.repo.get("patients", record_id)["first_name"], name)
        self.assertEqual(len(self.repo.list("patients", search="O'Neil")), 1)
        self.assertEqual(self.repo.list("patients", search="' OR 1=1 --"), [])
        with connect(self.db) as con:
            self.assertIsNotNone(
                con.execute("SELECT name FROM sqlite_master WHERE name='patients'").fetchone()
            )

    def test_referenced_record_cannot_be_deleted(self):
        patient = self.patient()
        professional = self.professional()
        service = self.service()
        with unit_of_work(self.db) as con:
            con.execute(
                "INSERT INTO appointments "
                "(patient_id,professional_id,service_id,start_at,end_at) "
                "VALUES(?,?,?,?,?)",
                (patient, professional, service, "2026-12-02T10:00", "2026-12-02T10:30"),
            )
        for entity, record_id in (
            ("patients", patient), ("professionals", professional), ("services", service)
        ):
            with self.subTest(entity=entity):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.repo.delete(entity, record_id)
                self.assertIsNotNone(self.repo.get(entity, record_id))
        self.assertEqual(len(self.repo.audit_recent()), 3)

    def test_invalid_duration_is_enforced(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.insert("services", {
                "service_code": "BAD", "name": "Too short", "duration_minutes": 20
            })

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "records.py"),
             "--database", str(self.db), *args],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )

    def test_cli_create_list_update_get_delete(self):
        fields = [
            "patient_code=PAT-CLI", "first_name=Sam", "last_name=Taylor",
            "email=sam@example.test", "phone=123", "date_of_birth=1990-02-01",
        ]
        created = self.cli("create", "patients", *fields)
        self.assertEqual(created.returncode, 0, created.stderr)
        record_id = json.loads(created.stdout)["id"]
        found = self.cli("list", "patients", "--search", "PAT-CLI")
        self.assertEqual(found.returncode, 0, found.stderr)
        self.assertEqual(len(json.loads(found.stdout)), 1)
        updated = self.cli("update", "patients", str(record_id), "active=0")
        self.assertEqual(updated.returncode, 0, updated.stderr)
        got = self.cli("get", "patients", str(record_id))
        self.assertEqual(json.loads(got.stdout)["active"], 0)
        deleted = self.cli("delete", "patients", str(record_id))
        self.assertEqual(deleted.returncode, 0, deleted.stderr)
        self.assertEqual(json.loads(self.cli("list", "patients").stdout), [])

    def test_cli_rejects_bad_input(self):
        result = self.cli("create", "services", "service_code=X", "name=Invalid", "duration_minutes=18")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Error:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        result = self.cli("create", "patients", "id=200")
        self.assertEqual(result.returncode, 1)


if __name__ == "__main__":
    unittest.main()