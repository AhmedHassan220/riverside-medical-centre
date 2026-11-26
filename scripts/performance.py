"""Repeatable synthetic SQLite query benchmark for Phase 5.

These timings measure single-process query latency only. They are not a
concurrent-user capacity estimate or production clinical performance claim.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta
import json
from pathlib import Path
import platform
import sqlite3
import statistics
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from riverside.appointments import AppointmentService  # noqa: E402
from riverside.db import connect, initialize, unit_of_work  # noqa: E402
from riverside.repository import Repository  # noqa: E402
from riverside.reports import dashboard, operational_reports  # noqa: E402


def seed(path, patients=400, professionals=24, visits=1200):
    if visits > 4000 or patients > 5000 or professionals > 100:
        raise ValueError("Synthetic benchmark inputs exceed safe local bounds")
    if patients < 40 or professionals < 4 or visits < 20:
        raise ValueError("Minimums: 40 patients, 4 professionals, 20 appointments")
    initialize(path)
    with unit_of_work(path) as con:
        con.executemany(
            "INSERT INTO patients(patient_code,first_name,last_name,email,phone,date_of_birth)"
            " VALUES(?,?,?,?,?,?)",
            [
                (f"SIM-{i:05d}", "Sample", f"Person{i:05d}",
                 f"person{i}@example.test", "0200000000", "1980-01-01")
                for i in range(patients)
            ],
        )
        con.executemany(
            "INSERT INTO professionals(staff_code,full_name,role,specialism)"
            " VALUES(?,?,?,?)",
            [
                (f"STF-{i:04d}", f"Dr Sample {i:04d}", "GP", "General")
                for i in range(professionals)
            ],
        )
        con.execute(
            "INSERT INTO services(service_code,name,duration_minutes)"
            " VALUES('SIM-30','Synthetic consultation',30)"
        )

        # One appointment per professional per working day, with a patient
        # not reused on the same day. Raw insertion is load generation only.
        day = date(2026, 1, 5)
        batches = []
        index = 0
        per_day = min(professionals, patients)
        while index < visits:
            if day.weekday() < 5:
                for provider in range(per_day):
                    if index >= visits:
                        break
                    patient_id = (index % patients) + 1
                    professional_id = provider + 1
                    start = f"{day.isoformat()}T10:00"
                    end = f"{day.isoformat()}T10:30"
                    status = ("completed" if index % 3 == 0 else
                              "cancelled" if index % 7 == 0 else "scheduled")
                    batches.append((patient_id, professional_id, 1, start, end, status))
                    index += 1
            day += timedelta(days=1)
        con.executemany(
            "INSERT INTO appointments("
            "patient_id,professional_id,service_id,start_at,end_at,status)"
            " VALUES(?,?,?,?,?,?)",
            batches,
        )
    with connect(path) as con:
        integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
        foreign_keys = con.execute("PRAGMA foreign_key_check").fetchall()
        if integrity != "ok" or foreign_keys:
            raise RuntimeError("Synthetic benchmark database failed integrity checks")


def distribution(call, samples):
    duration = []
    for _ in range(samples):
        start = perf_counter()
        call()
        duration.append((perf_counter() - start) * 1000)
    data = sorted(duration)
    return {
        "median_ms": round(statistics.median(data), 3),
        "p95_ms": round(data[min(len(data) - 1, int(len(data) * 0.95))], 3),
        "max_ms": round(data[-1], 3),
        "samples": samples,
    }


def benchmark(path, samples, patients, professionals, visits):
    repo = Repository(path)
    appt = AppointmentService(path)
    tests = {
        "patient_name_search": lambda: repo.list("patients", search="Person001", limit=50),
        "appointments_by_professional": lambda: appt.list(professional_id=1, limit=200),
        "upcoming_dashboard": lambda: dashboard(path, "2026-05-01T09:00"),
        "grouped_reports": lambda: operational_reports(path),
    }
    measurements = {}
    for label, call in tests.items():
        call()  # warm cache
        measurements[label] = distribution(call, samples)
    with connect(path) as con:
        plan = [
            dict(row) for row in con.execute(
                "EXPLAIN QUERY PLAN SELECT * FROM appointments "
                "WHERE professional_id=? AND start_at>=?",
                (1, "2026-01-01T00:00"),
            )
        ]
        indexes = sorted(row["name"] for row in con.execute(
            "SELECT name FROM sqlite_master WHERE type='index' "
            "AND name LIKE 'idx_%'"
        ))
    return {
        "synthetic_rows": {
            "patients": patients, "professionals": professionals, "appointments": visits,
        },
        "environment": {"python": platform.python_version(), "os": platform.system()},
        "query_timings": measurements,
        "professional_lookup_plan": [step["detail"] for step in plan],
        "indexes": indexes,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Local synthetic SQLite performance evidence")
    parser.add_argument("--samples", type=int, default=75)
    parser.add_argument("--patients", type=int, default=400)
    parser.add_argument("--professionals", type=int, default=24)
    parser.add_argument("--appointments", type=int, default=1200)
    args = parser.parse_args(argv)
    if args.samples < 10 or args.samples > 500:
        parser.error("Samples must be 10-500")
    with TemporaryDirectory(prefix="riverside_perf_") as directory:
        path = Path(directory) / "benchmark.sqlite3"
        seed(path, args.patients, args.professionals, args.appointments)
        results = benchmark(
            path, args.samples, args.patients, args.professionals, args.appointments
        )
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
