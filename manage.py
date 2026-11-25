"""Local setup commands: init, add-user, seed, check.

The demonstration runs only on localhost and uses fictional records.
"""
from __future__ import annotations

import argparse
from datetime import timedelta
from getpass import getpass
from pathlib import Path
import secrets
import sqlite3

from riverside.appointments import AppointmentService, clinic_now
from riverside.auth import create_user, user_by_name
from riverside.db import DEFAULT_DATABASE, connect, initialize, unit_of_work
from riverside.repository import Repository


def seed(path):
    repo = Repository(path)
    patients = [
        ("RIV-001", "Ava", "Sample", "ava.sample@example.test", "020 0000 1001", "1993-03-14"),
        ("RIV-002", "Noah", "Example", "noah.example@example.test", "020 0000 1002", "1986-07-22"),
        ("RIV-003", "Mia", "Test", "mia.test@example.test", "020 0000 1003", "2001-09-09"),
    ]
    for code, first, last, email, phone, dob in patients:
        if not repo.list("patients", search=code):
            repo.insert("patients", {
                "patient_code": code, "first_name": first, "last_name": last,
                "email": email, "phone": phone, "date_of_birth": dob,
            })
    staff = [
        ("STF-001", "Dr Rowan Demo", "General Practitioner", "General Medicine"),
        ("STF-002", "Nurse Taylor Example", "Practice Nurse", "Preventive Care"),
    ]
    for code, name, role, specialty in staff:
        if not repo.list("professionals", search=code):
            repo.insert("professionals", {
                "staff_code": code, "full_name": name, "role": role,
                "specialism": specialty,
            })
    services = [
        ("CONSULT", "General consultation", 30, "Fictional routine consultation"),
        ("CHECKUP", "Health check", 30, "Fictional check-up"),
        ("VACCINE", "Vaccination appointment", 15, "Fictional preventive visit"),
    ]
    for code, name, minutes, desc in services:
        if not repo.list("services", search=code):
            repo.insert("services", {
                "service_code": code, "name": name, "duration_minutes": minutes,
                "description": desc,
            })
    now = clinic_now()
    with connect(path) as con:
        has_visits = con.execute("SELECT EXISTS(SELECT 1 FROM appointments)").fetchone()[0]
        ids = {
            table: [r["id"] for r in con.execute(f"SELECT id FROM {table} ORDER BY id")]
            for table in ("patients", "professionals", "services")
        }
    if not has_visits:
        future = (now + timedelta(days=1)).replace(
            hour=10, minute=0, second=0, microsecond=0
        )
        while future.weekday() > 4:
            future += timedelta(days=1)
        appointments = AppointmentService(path)
        for index in range(3):
            start = future + timedelta(minutes=index * 60)
            appointments.book(
                ids["patients"][index], ids["professionals"][index % 2],
                ids["services"][index], start.strftime("%Y-%m-%dT%H:%M"),
            )
        past = (now - timedelta(days=7)).replace(
            hour=11, minute=0, second=0, microsecond=0
        )
        while past.weekday() > 4:
            past -= timedelta(days=1)
        with unit_of_work(path) as con:
            begin = past.strftime("%Y-%m-%dT%H:%M")
            end = (past + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M")
            cursor = con.execute(
                "INSERT INTO appointments(patient_id,professional_id,service_id,"
                "start_at,end_at,status) VALUES(?,?,?,?,?,'completed')",
                (ids["patients"][0], ids["professionals"][0], ids["services"][0], begin, end),
            )
            con.execute(
                "INSERT INTO appointment_records(appointment_id,outcome,administrative_notes) "
                "VALUES(?,?,?)",
                (cursor.lastrowid, "Attendance recorded", "Synthetic demonstration only"),
            )
    print("Synthetic records ready. No real patient data was created.")


def check(path):
    with connect(path) as con:
        integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
        violations = con.execute("PRAGMA foreign_key_check").fetchall()
        table_names = {
            row[0] for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    required = {"patients", "professionals", "services", "appointments",
                "appointment_records", "users", "audit_log"}
    okay = integrity == "ok" and not violations and required.issubset(table_names)
    print(f"SQLite integrity: {integrity}; FK violations: {len(violations)}")
    if not okay:
        raise SystemExit(1)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Riverside local demonstration setup")
    parser.add_argument("command", choices=("init", "add-user", "seed", "check"))
    parser.add_argument("--db", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--username", default="admin")
    parser.add_argument("--role", choices=("admin", "receptionist"), default="receptionist")
    args = parser.parse_args(argv)
    path = args.db.expanduser().resolve()

    if args.command == "check":
        if not path.is_file():
            parser.error("Database does not exist; run init first")
        check(path)
        return

    path.parent.mkdir(parents=True, exist_ok=True)
    initialize(path)
    if args.command == "init":
        if user_by_name(path, "admin") is None:
            password = secrets.token_urlsafe(20)
            create_user(path, "admin", password, "admin")
            print("Initial local admin username: admin")
            print("Initial local admin password (shown once): " + password)
        else:
            print("Existing administrator retained (password unchanged)")
    elif args.command == "add-user":
        password = getpass("New local account password (12+ characters): ")
        try:
            create_user(path, args.username, password, args.role)
        except (ValueError, sqlite3.IntegrityError) as exc:
            parser.error(str(exc))
        print(f"Created {args.role} account: {args.username}")
    else:
        seed(path)


if __name__ == "__main__":
    main()
