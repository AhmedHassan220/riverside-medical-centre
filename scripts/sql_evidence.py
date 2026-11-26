"""Produce reproducible SQL evidence from a synthetic in-memory workflow.

Demonstrates tables, foreign keys, a multi-table JOIN, aggregate reporting,
index use and integrity checks. No real patient data or server is required.
"""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from riverside.appointments import AppointmentService  # noqa: E402
from riverside.db import connect, initialize  # noqa: E402
from riverside.repository import Repository  # noqa: E402
from riverside.reports import operational_reports  # noqa: E402


def gather():
    with TemporaryDirectory(prefix="riverside_sql_evidence_") as directory:
        db = Path(directory) / "evidence.sqlite3"
        initialize(db)
        repo = Repository(db)
        patient = repo.insert("patients", {
            "patient_code": "SYN-001", "first_name": "Sample",
            "last_name": "Patient", "email": "sample@example.test",
            "phone": "0200000000", "date_of_birth": "1990-01-01",
        })
        professional = repo.insert("professionals", {
            "staff_code": "SYN-DR", "full_name": "Dr Synthetic",
            "role": "GP", "specialism": "General",
        })
        service = repo.insert("services", {
            "service_code": "SYN-SV", "name": "Synthetic consultation",
            "duration_minutes": 30,
        })
        scheduler = AppointmentService(db, clock=lambda: datetime(2026, 1, 1, 8))
        appointment = scheduler.book(
            patient, professional, service, "2026-01-05T10:00"
        )
        after = AppointmentService(db, clock=lambda: datetime(2026, 1, 6, 9))
        after.set_status(appointment, "completed")
        after.record_outcome(appointment, "Attended", "Fictional example only")
        with connect(db) as con:
            tables = sorted(
                row["name"] for row in con.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )
            )
            relations = [
                dict(row) for row in con.execute(
                    "PRAGMA foreign_key_list('appointments')"
                )
            ]
            joined = [
                dict(row) for row in con.execute(
                    """SELECT a.id, p.patient_code, h.full_name AS professional,
                              s.name AS service, a.start_at, a.status, o.outcome
                       FROM appointments a
                       JOIN patients p ON p.id=a.patient_id
                       JOIN professionals h ON h.id=a.professional_id
                       JOIN services s ON s.id=a.service_id
                       LEFT JOIN appointment_records o ON o.appointment_id=a.id
                       ORDER BY a.start_at DESC"""
                )
            ]
            query_plan = [
                row["detail"] for row in con.execute(
                    "EXPLAIN QUERY PLAN SELECT * FROM appointments "
                    "WHERE professional_id=? AND start_at>=?",
                    (professional, "2026-01-01T00:00"),
                )
            ]
            integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
            foreign_key_violations = len(
                con.execute("PRAGMA foreign_key_check").fetchall()
            )
        reports = operational_reports(db)
        if (
            len(tables) != 7 or len(joined) != 1
            or joined[0]["outcome"] != "Attended"
            or integrity != "ok" or foreign_key_violations
            or not any("idx_appointments_professional_time" in step for step in query_plan)
        ):
            raise AssertionError("SQL verification failed")
        return {
            "tables": tables,
            "appointment_foreign_keys": [
                {"from": row["from"], "to_table": row["table"], "to_column": row["to"]}
                for row in relations
            ],
            "joined_synthetic_appointment": joined,
            "grouped_service_report": reports["by_service"],
            "index_query_plan": query_plan,
            "sqlite_integrity_check": integrity,
            "foreign_key_violations": foreign_key_violations,
        }


if __name__ == "__main__":
    print(json.dumps(gather(), indent=2))
