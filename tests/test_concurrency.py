"""Parallel booking tests for the Phase 3 DB overlap triggers."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest

from riverside.appointments import AppointmentError, AppointmentService
from riverside.db import connect, initialize
from riverside.repository import Repository


class ConcurrentBookingTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="riverside_parallel_")
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "bookings.sqlite3"
        initialize(self.db)
        repo = Repository(self.db)
        self.people = [
            repo.insert("patients", {
                "patient_code": f"PAT-{idx}", "first_name": "Fictional",
                "last_name": f"Person{idx}", "email": f"fake{idx}@example.test",
                "phone": "0200000000", "date_of_birth": "1990-01-01",
            })
            for idx in range(4)
        ]
        self.professionals = [
            repo.insert("professionals", {
                "staff_code": f"DR-{idx}", "full_name": f"Dr Test {idx}",
                "role": "GP", "specialism": "Fictional",
            })
            for idx in range(4)
        ]
        self.service = repo.insert("services", {
            "service_code": "TEST-30", "name": "Test consultation",
            "duration_minutes": 30,
        })

    def parallel(self, assignments):
        barrier = Barrier(len(assignments))
        def attempt(pair):
            patient, professional = pair
            barrier.wait(timeout=5)
            try:
                return ("created", AppointmentService(
                    self.db, clock=lambda: datetime(2026, 11, 26, 8)
                ).book(patient, professional, self.service, "2026-12-02T10:00"))
            except AppointmentError:
                return ("conflict", None)

        with ThreadPoolExecutor(max_workers=len(assignments)) as pool:
            results = list(pool.map(attempt, assignments))
        self.assertEqual(
            [result for result, _ in results].count("created"), 1,
            f"Multiple concurrent bookings created for a conflicting slot: {results}",
        )
        self.assertEqual(
            [result for result, _ in results].count("conflict"), len(assignments) - 1,
        )
        with connect(self.db) as con:
            self.assertEqual(
                con.execute("SELECT COUNT(*) FROM appointments").fetchone()[0], 1
            )
            self.assertEqual(
                con.execute("PRAGMA integrity_check").fetchone()[0], "ok"
            )

    def test_simultaneous_professional_conflict(self):
        self.parallel([(person, self.professionals[0]) for person in self.people])

    def test_simultaneous_patient_conflict_across_staff(self):
        self.parallel([(self.people[0], person) for person in self.professionals])


if __name__ == "__main__":
    unittest.main()
