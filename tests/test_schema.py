"""Phase 1 tests for relational integrity; no external dependencies."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from riverside.db import connect, initialize, unit_of_work


class SchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = TemporaryDirectory(prefix="riverside_schema_")
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "test.sqlite3"
        initialize(self.path)

    def create_patient(self, code="P-001") -> int:
        with unit_of_work(self.path) as con:
            return con.execute(
                "INSERT INTO patients(patient_code,first_name,last_name,email,phone,date_of_birth) VALUES(?,?,?,?,?,?)",
                (code, "Taylor", "Brook", "taylor@example.test", "0200000000", "1990-01-01"),
            ).lastrowid

    def create_professional(self, code="DR-01") -> int:
        with unit_of_work(self.path) as con:
            return con.execute(
                "INSERT INTO professionals(staff_code,full_name,role,specialism) VALUES(?,?,?,?)",
                (code, "Alex Reed", "GP", "Primary care"),
            ).lastrowid

    def create_service(self, code="SV-01") -> int:
        with unit_of_work(self.path) as con:
            return con.execute(
                "INSERT INTO services(service_code,name,duration_minutes) VALUES(?,?,?)",
                (code, "Routine check", 30),
            ).lastrowid

    def create_booking(self, patient_id, professional_id, service_id, start_at, status="scheduled") -> int:
        finish = datetime.fromisoformat(start_at) + timedelta(minutes=30)
        with unit_of_work(self.path) as con:
            return con.execute(
                "INSERT INTO appointments(patient_id,professional_id,service_id,start_at,end_at,status) VALUES(?,?,?,?,?,?)",
                (patient_id, professional_id, service_id, start_at, finish.strftime("%Y-%m-%dT%H:%M"), status),
            ).lastrowid

    def test_seven_tables_exist(self):
        with connect(self.path) as con:
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue({"patients", "professionals", "services", "appointments", "appointment_records", "users", "audit_log"}.issubset(tables))

    def test_integrity_and_foreign_keys(self):
        with connect(self.path) as con:
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(con.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_initialization_is_repeatable(self):
        self.create_patient()
        initialize(self.path)
        with connect(self.path) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM patients").fetchone()[0], 1)

    def test_unique_patient_identifier(self):
        self.create_patient()
        with self.assertRaises(sqlite3.IntegrityError):
            self.create_patient()

    def test_service_duration_restricted(self):
        with self.assertRaises(sqlite3.IntegrityError):
            with unit_of_work(self.path) as con:
                con.execute("INSERT INTO services(service_code,name,duration_minutes) VALUES('BAD','Bad',25)")

    def test_references_are_enforced(self):
        staff = self.create_professional()
        service = self.create_service()
        with self.assertRaises(sqlite3.IntegrityError):
            self.create_booking(9999, staff, service, "2026-12-01T09:00")

    def test_referenced_patient_cannot_be_deleted(self):
        patient = self.create_patient()
        staff = self.create_professional()
        service = self.create_service()
        self.create_booking(patient, staff, service, "2026-12-01T09:00")
        with self.assertRaises(sqlite3.IntegrityError):
            with unit_of_work(self.path) as con:
                con.execute("DELETE FROM patients WHERE id=?", (patient,))

    def test_overlapping_professional_booking_rejected(self):
        p1 = self.create_patient("P-001")
        p2 = self.create_patient("P-002")
        staff = self.create_professional()
        service = self.create_service()
        self.create_booking(p1, staff, service, "2026-12-01T09:00")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "professional appointment conflict"):
            self.create_booking(p2, staff, service, "2026-12-01T09:15")

    def test_overlapping_patient_booking_rejected(self):
        patient = self.create_patient()
        s1 = self.create_professional("DR-01")
        s2 = self.create_professional("DR-02")
        service = self.create_service()
        self.create_booking(patient, s1, service, "2026-12-01T09:00")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "patient appointment conflict"):
            self.create_booking(patient, s2, service, "2026-12-01T09:15")

    def test_cancelled_booking_releases_slot(self):
        patient = self.create_patient()
        staff = self.create_professional()
        service = self.create_service()
        self.create_booking(patient, staff, service, "2026-12-01T09:00", "cancelled")
        self.assertGreater(self.create_booking(patient, staff, service, "2026-12-01T09:00"), 0)

    def test_one_outcome_per_appointment(self):
        patient = self.create_patient()
        staff = self.create_professional()
        service = self.create_service()
        aid = self.create_booking(patient, staff, service, "2026-12-01T09:00", "completed")
        with unit_of_work(self.path) as con:
            con.execute("INSERT INTO appointment_records(appointment_id,outcome) VALUES(?,?)", (aid, "Attended"))
        with self.assertRaises(sqlite3.IntegrityError):
            with unit_of_work(self.path) as con:
                con.execute("INSERT INTO appointment_records(appointment_id,outcome) VALUES(?,?)", (aid, "Duplicate"))

    def test_failed_transaction_rolls_back(self):
        with self.assertRaises(sqlite3.IntegrityError):
            with unit_of_work(self.path) as con:
                con.execute("INSERT INTO patients(patient_code,first_name,last_name,email,phone,date_of_birth) VALUES('P-001','Pat','One','a@test.example','0','1990-01-01')")
                con.execute("INSERT INTO patients(patient_code,first_name,last_name,email,phone,date_of_birth) VALUES('P-001','Pat','Two','b@test.example','0','1990-01-01')")
        with connect(self.path) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM patients").fetchone()[0], 0)

    def test_required_indexes_and_triggers_exist(self):
        with connect(self.path) as con:
            indexes = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='index'")}
            triggers = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
        self.assertIn("idx_appointments_professional_time", indexes)
        self.assertIn("idx_appointments_patient_time", indexes)
        self.assertIn("appt_no_overlap_insert", triggers)
        self.assertIn("appt_no_overlap_update", triggers)


if __name__ == "__main__":
    unittest.main()
