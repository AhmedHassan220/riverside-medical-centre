"""Phase 3 scheduling, availability and outcome regression tests (stdlib only)."""
from __future__ import annotations

from datetime import datetime, timedelta
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from riverside.appointments import AppointmentError, AppointmentService, clinic_now
from riverside.db import connect, initialize
from riverside.repository import Repository

ROOT = Path(__file__).resolve().parents[1]
MORNING = datetime(2026, 12, 2, 8, 0)


class AppointmentTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="riverside_phase3_")
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "test.sqlite3"
        initialize(self.db)
        self.repo = Repository(self.db)
        self.patient = self.repo.insert("patients", {
            "patient_code": "P-001", "first_name": "Taylor", "last_name": "Brook",
            "email": "taylor@example.test", "phone": "000001",
            "date_of_birth": "1990-01-01",
        })
        self.patient2 = self.repo.insert("patients", {
            "patient_code": "P-002", "first_name": "Jordan", "last_name": "Reed",
            "email": "jordan@example.test", "phone": "000002",
            "date_of_birth": "1992-02-02",
        })
        self.staff = self.repo.insert("professionals", {
            "staff_code": "DR-001", "full_name": "Alex", "role": "GP", "specialism": "General",
        })
        self.staff2 = self.repo.insert("professionals", {
            "staff_code": "DR-002", "full_name": "Morgan", "role": "GP", "specialism": "General",
        })
        self.service = self.repo.insert("services", {
            "service_code": "SV-001", "name": "Consultation", "duration_minutes": 30,
        })
        self.service60 = self.repo.insert("services", {
            "service_code": "SV-002", "name": "Long visit", "duration_minutes": 60,
        })
        self.app = AppointmentService(self.db, clock=lambda: MORNING)

    def book(self, start="2026-12-02T10:00", **kw):
        return self.app.book(
            kw.get("patient_id", self.patient),
            kw.get("professional_id", self.staff),
            kw.get("service_id", self.service),
            start,
        )

    def test_booking_and_duration(self):
        aid = self.book()
        row = self.app.get(aid)
        self.assertEqual(row["status"], "scheduled")
        self.assertEqual(row["start_at"], "2026-12-02T10:00")
        self.assertEqual(row["end_at"], "2026-12-02T10:30")

    def test_long_service_duration(self):
        aid = self.book("2026-12-02T15:45", service_id=self.service60)
        self.assertEqual(self.app.get(aid)["end_at"], "2026-12-02T16:45")

    def test_appointment_not_found(self):
        self.assertIsNone(self.app.get(991))
        with self.assertRaises(AppointmentError):
            self.app.reschedule(991, "2026-12-02T12:00")
        with self.assertRaises(AppointmentError):
            self.app.set_status(991, "cancelled")

    def test_weekends_and_office_hours_rejected(self):
        for start in (
            "2026-12-05T10:00", "2026-12-06T10:00",
            "2026-12-02T08:45", "2026-12-02T16:45",
            "2026-12-02T10:10", "2026-12-02T10:01",
        ):
            with self.subTest(start=start), self.assertRaises(AppointmentError):
                self.book(start)

    def test_end_of_day_exact_boundary_allowed(self):
        aid = self.book("2026-12-02T16:30")
        self.assertEqual(self.app.get(aid)["end_at"], "2026-12-02T17:00")
        with self.assertRaises(AppointmentError):
            self.book("2026-12-02T16:15", service_id=self.service60)

    def test_invalid_datetime_rejected(self):
        for val in ("2026-12-02", "2026-12-02T10:00:00", "wrong", "2026-12-02T25:00"):
            with self.subTest(val=val), self.assertRaises(AppointmentError):
                self.book(val)

    def test_no_past_or_current_booking(self):
        at_ten = AppointmentService(self.db, clock=lambda: datetime(2026, 12, 2, 10, 0))
        with self.assertRaisesRegex(AppointmentError, "future"):
            at_ten.book(self.patient, self.staff, self.service, "2026-12-02T10:00")
        with self.assertRaises(AppointmentError):
            self.book("2026-12-01T10:00")

    def test_nonexistent_and_inactive_assignments(self):
        with self.assertRaises(AppointmentError):
            self.book(patient_id=999)
        with self.assertRaises(AppointmentError):
            self.book(professional_id=999)
        with self.assertRaises(AppointmentError):
            self.book(service_id=999)
        self.repo.update("patients", self.patient, {"active": 0})
        with self.assertRaisesRegex(AppointmentError, "inactive"):
            self.book()

    def test_professional_overlap_rejected(self):
        self.book()
        with self.assertRaisesRegex(AppointmentError, "professional appointment conflict"):
            self.book("2026-12-02T10:15", patient_id=self.patient2)
        self.assertEqual(len(self.app.list()), 1)

    def test_patient_overlap_rejected_with_different_staff(self):
        self.book()
        with self.assertRaisesRegex(AppointmentError, "patient appointment conflict"):
            self.book("2026-12-02T10:15", professional_id=self.staff2)
        self.assertEqual(len(self.app.list()), 1)

    def test_adjacent_booking_allowed(self):
        self.book()
        aid = self.book("2026-12-02T10:30", patient_id=self.patient2)
        self.assertGreater(aid, 0)

    def test_list_filters_status_patient_staff(self):
        self.book()
        later = self.book("2026-12-02T11:00", patient_id=self.patient2, professional_id=self.staff2)
        self.app.set_status(later, "cancelled")
        self.assertEqual(len(self.app.list()), 2)
        self.assertEqual(len(self.app.list(status="scheduled")), 1)
        self.assertEqual(len(self.app.list(status="cancelled")), 1)
        self.assertEqual(len(self.app.list(patient_id=self.patient)), 1)
        self.assertEqual(len(self.app.list(professional_id=self.staff2)), 1)
        with self.assertRaises(AppointmentError):
            self.app.list(status="SCHEDULED")

    def test_invalid_limits_and_ids(self):
        for limit in (0, -1, True, "12"):
            with self.subTest(limit=limit), self.assertRaises(AppointmentError):
                self.app.list(limit=limit)
        for identifier in ("nope", -1, 0, True, "01"):
            with self.subTest(identifier=identifier), self.assertRaises(AppointmentError):
                self.app.get(identifier)

    def test_cancel_releases_slot(self):
        first = self.book()
        cancelled = self.app.set_status(first, "cancelled")
        self.assertEqual(cancelled["status"], "cancelled")
        reopened = self.book()
        self.assertGreater(reopened, first)

    def test_completed_and_noshow_retain_slot(self):
        first = self.book()
        later = AppointmentService(self.db, clock=lambda: datetime(2026, 12, 3, 12))
        later.set_status(first, "completed")
        with self.assertRaises(AppointmentError):
            self.book(patient_id=self.patient2)
        second = self.book("2026-12-02T11:00", patient_id=self.patient2)
        later.set_status(second, "no_show")
        with self.assertRaises(AppointmentError):
            self.book("2026-12-02T11:00", patient_id=self.patient)

    def test_status_not_before_start_or_end(self):
        first = self.book()
        for status in ("completed", "no_show"):
            with self.subTest(status=status), self.assertRaises(AppointmentError):
                self.app.set_status(first, status)
        self.assertEqual(self.app.get(first)["status"], "scheduled")
        at_start = AppointmentService(self.db, clock=lambda: datetime(2026, 12, 2, 10, 0))
        at_start.set_status(first, "completed")
        self.assertEqual(self.app.get(first)["status"], "completed")

    def test_status_final_and_invalid_transition(self):
        first = self.book()
        self.app.set_status(first, "cancelled")
        for status in ("cancelled", "completed", "no_show"):
            with self.subTest(status=status), self.assertRaises(AppointmentError):
                self.app.set_status(first, status)
        with self.assertRaises(AppointmentError):
            self.app.set_status(first, "scheduled")

    def test_successful_rescheduling_updates_time_and_service(self):
        first = self.book()
        updated = self.app.reschedule(
            first, "2026-12-02T13:00",
            professional_id=self.staff2, service_id=self.service60,
        )
        self.assertEqual(updated["start_at"], "2026-12-02T13:00")
        self.assertEqual(updated["end_at"], "2026-12-02T14:00")
        self.assertEqual(updated["professional_id"], self.staff2)
        self.assertEqual(updated["service_id"], self.service60)

    def test_reschedule_conflict_rolls_back(self):
        first = self.book()
        second = self.book("2026-12-02T11:00", patient_id=self.patient2)
        with self.assertRaises(AppointmentError):
            self.app.reschedule(second, "2026-12-02T10:15")
        self.assertEqual(self.app.get(second)["start_at"], "2026-12-02T11:00")
        changes = [r for r in self.app_audit() if r["action"] == "reschedule"]
        self.assertEqual(changes, [])

    def test_cancelled_not_rescheduled(self):
        first = self.book()
        self.app.set_status(first, "cancelled")
        with self.assertRaises(AppointmentError):
            self.app.reschedule(first, "2026-12-02T12:00")

    def test_reschedule_rejects_past_time(self):
        first = self.book()
        with self.assertRaises(AppointmentError):
            self.app.reschedule(first, "2026-12-02T08:00")

    def test_availability_uses_office_hours_and_duration(self):
        slots = self.app.availability(self.staff, self.service, "2026-12-02")
        self.assertEqual(slots[0], "2026-12-02T09:00")
        self.assertEqual(slots[-1], "2026-12-02T16:30")
        self.assertEqual(len(slots), 31)
        self.assertEqual(len(self.app.availability(self.staff, self.service60, "2026-12-02")), 29)

    def test_availability_omits_overlapping_slots(self):
        self.book()
        slots = self.app.availability(self.staff, self.service, "2026-12-02")
        self.assertNotIn("2026-12-02T09:45", slots)
        self.assertNotIn("2026-12-02T10:00", slots)
        self.assertNotIn("2026-12-02T10:15", slots)
        self.assertIn("2026-12-02T10:30", slots)

    def test_availability_patient_conflict_across_staff(self):
        self.book()
        without = self.app.availability(self.staff2, self.service, "2026-12-02")
        with_patient = self.app.availability(self.staff2, self.service, "2026-12-02", patient_id=self.patient)
        self.assertIn("2026-12-02T10:00", without)
        self.assertNotIn("2026-12-02T10:00", with_patient)

    def test_cancelled_slot_reappears_in_availability(self):
        first = self.book()
        self.app.set_status(first, "cancelled")
        self.assertIn("2026-12-02T10:00", self.app.availability(self.staff, self.service, "2026-12-02"))

    def test_weekend_and_bad_date_availability(self):
        self.assertEqual(self.app.availability(self.staff, self.service, "2026-12-05"), [])
        with self.assertRaises(AppointmentError):
            self.app.availability(self.staff, self.service, "wrong")
        with self.assertRaises(AppointmentError):
            self.app.availability(self.staff, self.service, "2026-12-02T10:00")

    def test_availability_rejects_inactive_staff(self):
        self.repo.update("professionals", self.staff, {"active": 0})
        with self.assertRaises(AppointmentError):
            self.app.availability(self.staff, self.service, "2026-12-02")

    def test_outcome_requires_completion(self):
        aid = self.book()
        with self.assertRaisesRegex(AppointmentError, "completed"):
            self.app.record_outcome(aid, "Attended")
        self.assertIsNone(self.app.get_outcome(aid))

    def test_outcome_record_update_and_followup(self):
        aid = self.book()
        later = AppointmentService(self.db, clock=lambda: datetime(2026, 12, 3, 12))
        later.set_status(aid, "completed")
        rid = later.record_outcome(
            aid, "Attended", "Arranged review", "2026-12-10"
        )
        self.assertGreater(rid, 0)
        row = later.get_outcome(aid)
        self.assertEqual(row["outcome"], "Attended")
        self.assertEqual(row["follow_up_date"], "2026-12-10")
        self.assertEqual(later.update_outcome(aid, "Reviewed"), rid)
        self.assertEqual(later.get_outcome(aid)["outcome"], "Reviewed")

    def test_duplicate_outcome_rejected(self):
        aid = self.book()
        later = AppointmentService(self.db, clock=lambda: datetime(2026, 12, 3, 12))
        later.set_status(aid, "completed")
        later.record_outcome(aid, "Attended")
        with self.assertRaises(AppointmentError):
            later.record_outcome(aid, "Double")
        with connect(self.db) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM appointment_records").fetchone()[0], 1)

    def test_invalid_outcome_text_and_date(self):
        aid = self.book()
        later = AppointmentService(self.db, clock=lambda: datetime(2026, 12, 3, 12))
        later.set_status(aid, "completed")
        for text in ("", "  ", "x" * 161):
            with self.subTest(text=text[:8]), self.assertRaises(AppointmentError):
                later.record_outcome(aid, text)
        with self.assertRaises(AppointmentError):
            later.record_outcome(aid, "Reviewed", follow_up_date="not-a-date")
        with self.assertRaises(AppointmentError):
            later.record_outcome(aid, "Reviewed", administrative_notes="x" * 601)

    def test_audit_actions_and_rollback(self):
        first = self.book()
        self.app.reschedule(first, "2026-12-02T12:00")
        self.app.set_status(first, "cancelled")
        self.assertEqual(
            [x["action"] for x in self.app_audit()[:3]],
            ["cancelled", "reschedule", "create"],
        )
        with self.assertRaises(AppointmentError):
            self.app.set_status(first, "completed")
        self.assertEqual(len(self.app_audit()), 9)  # 6 reference creates + 3 appointment actions

    def app_audit(self):
        return self.repo.audit_recent()

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "appointments.py"),
             "--database", str(self.db), *args],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )

    def test_cli_list_and_available(self):
        listed = self.cli("list")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual(json.loads(listed.stdout), [])
        future = clinic_now().date() + timedelta(days=8)
        while future.weekday() > 4:
            future += timedelta(days=1)
        free = self.cli("available", "--professional", str(self.staff),
                        "--service", str(self.service), "--date", future.isoformat())
        self.assertEqual(free.returncode, 0, free.stderr)
        self.assertTrue(json.loads(free.stdout))

    def test_cli_rejects_early_completion(self):
        future = clinic_now().date() + timedelta(days=8)
        while future.weekday() > 4:
            future += timedelta(days=1)
        start = f"{future.isoformat()}T10:00"
        booked = AppointmentService(self.db).book(self.patient, self.staff, self.service, start)
        result = self.cli("complete", str(booked))
        self.assertEqual(result.returncode, 1)
        self.assertIn("Error:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_cli_booking_reschedule_cancel_lifecycle(self):
        future = clinic_now().date() + timedelta(days=8)
        while future.weekday() > 4:
            future += timedelta(days=1)
        original = f"{future.isoformat()}T10:00"
        moved = f"{future.isoformat()}T11:00"
        created = self.cli(
            "book", "--patient", str(self.patient),
            "--professional", str(self.staff),
            "--service", str(self.service),
            "--start", original,
        )
        self.assertEqual(created.returncode, 0, created.stderr)
        aid = json.loads(created.stdout)["id"]
        got = self.cli("get", str(aid))
        self.assertEqual(json.loads(got.stdout)["start_at"], original)
        rescheduled = self.cli("reschedule", str(aid), "--start", moved)
        self.assertEqual(rescheduled.returncode, 0, rescheduled.stderr)
        self.assertEqual(json.loads(rescheduled.stdout)["start_at"], moved)
        self.assertEqual(
            len(json.loads(self.cli("list", "--status", "scheduled").stdout)), 1
        )
        cancelled = self.cli("cancel", str(aid))
        self.assertEqual(cancelled.returncode, 0, cancelled.stderr)
        self.assertEqual(json.loads(cancelled.stdout)["status"], "cancelled")
        self.assertIn(
            moved, json.loads(self.cli(
                "available", "--professional", str(self.staff),
                "--service", str(self.service), "--date", future.isoformat()
            ).stdout)
        )

    def test_cli_outcome_record_and_edit(self):
        aid = self.book()
        later = AppointmentService(self.db, clock=lambda: datetime(2026, 12, 3, 12))
        later.set_status(aid, "completed")
        created = self.cli("outcome", str(aid), "--text", "Attended", "--notes", "Review")
        self.assertEqual(created.returncode, 0, created.stderr)
        got = self.cli("outcome-get", str(aid))
        self.assertEqual(json.loads(got.stdout)["outcome"], "Attended")
        updated = self.cli("outcome-edit", str(aid), "--text", "Follow-up advised")
        self.assertEqual(updated.returncode, 0, updated.stderr)
        self.assertEqual(
            json.loads(self.cli("outcome-get", str(aid)).stdout)["outcome"],
            "Follow-up advised"
        )

    def test_cli_rejects_unknown_record(self):
        result = self.cli("cancel", "987654")
        self.assertEqual(result.returncode, 1)
        self.assertIn("not found", result.stderr.lower())


if __name__ == "__main__":
    unittest.main()