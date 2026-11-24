# Riverside Medical Centre

A local administrative database for fictional patient, staff, service and appointment records. The application is being reconstructed in five independent development phases using Python and SQLite.

## Phase 3 — Appointment scheduling

Phases 1 and 2 provide the relational database, administrative CRUD and
command-line data management. Phase 3 adds appointment booking, conflict
prevention, availability, rescheduling, cancellation, status changes, outcome
records and audit logs. The new workflows are available through
`scripts/appointments.py`.

**The web interface, login and dashboards are still planned for Phase 4.**
This repository remains a local synthetic-data demonstration.

### Requirements

- Python **3.10 or newer** (SQLite is included with Python)
- Git for cloning and checking version history
- No third-party Python packages for Phases 1–2
- Phase 3 uses the IANA `Europe/London` timezone. On Windows, install `tzdata`: `py -3 -m pip install -r requirements.txt` (also safe on Linux/macOS)

### Download this repository

```bash
git clone https://github.com/AhmedHassan220/riverside-medical-centre.git
cd riverside-medical-centre
```

This repository is private. GitHub authentication and repository access are required.

### Initialize and verify the database

The following commands work in PowerShell, Command Prompt, macOS or Linux when Python is available as `python`:

```bash
python scripts/init_db.py --database riverside.sqlite3
python scripts/init_db.py --database riverside.sqlite3 --check
python -m unittest discover -s tests -v
```

On Windows, use `py -3` in place of `python` if needed. Initialization creates the SQLite file locally; Git ignores it. The check command verifies table relationships, SQLite integrity and foreign-key consistency. Re-running initialization preserves existing data.

### Manage records from the command line (Phase 2)

First initialize a local database using the command above. Then create a fictional patient:

```bash
python scripts/records.py --database riverside.sqlite3 create patients patient_code=P-101 first_name=Taylor last_name=Brook email=taylor@example.test phone=000001 date_of_birth=1990-01-01
```

List and search:

```bash
python scripts/records.py --database riverside.sqlite3 list patients --search Taylor
python scripts/records.py --database riverside.sqlite3 list professionals
python scripts/records.py --database riverside.sqlite3 list services
```

Create a professional and a service:

```bash
python scripts/records.py --database riverside.sqlite3 create professionals staff_code=DR-001 full_name="Jordan Lee" role=GP specialism="Family medicine"
python scripts/records.py --database riverside.sqlite3 create services service_code=SV-001 name="Routine consultation" duration_minutes=30 description="General appointment"
```

Replace `1` below with an actual record ID returned by the create command:

```bash
python scripts/records.py --database riverside.sqlite3 get patients 1
python scripts/records.py --database riverside.sqlite3 update patients 1 phone=000002
python scripts/records.py --database riverside.sqlite3 delete patients 1
```

Deletion is blocked by SQLite if another record references the item. Every successful create/update/delete is written to `audit_log`. Names and email addresses above are fictional. See `docs/DATA_MANAGEMENT.md` and `docs/data_queries.sql` for further examples.

### Book and manage appointments (Phase 3)

After creating a fictional patient, professional and service using the
Phase 2 instructions below, check availability and book a future weekday:

```bash
python scripts/appointments.py --database riverside.sqlite3 available --professional 1 --service 1 --date 2026-12-02
python scripts/appointments.py --database riverside.sqlite3 book --patient 1 --professional 1 --service 1 --start 2026-12-02T10:00
python scripts/appointments.py --database riverside.sqlite3 list --status scheduled
```

Replace the example IDs and date with existing record IDs and a **future**
Monday–Friday date before running. To cancel a booking, use
`python scripts/appointments.py --database riverside.sqlite3 cancel 1`
with its actual appointment ID. Completion and outcome recording require
an appointment whose scheduled time has already begun. See
[`docs/APPOINTMENTS.md`](docs/APPOINTMENTS.md) for the full command reference,
office-hour rules, availability, rescheduling and outcome workflows.

### Database design

| Table | Responsibility |
|---|---|
| `patients` | Patient administrative identifiers and contact details |
| `professionals` | Staff details and specialisms |
| `services` | Available services and their durations |
| `appointments` | Patient/staff/service bookings and statuses |
| `appointment_records` | One outcome record per appointment |
| `users` | Application accounts and roles |
| `audit_log` | Traceable changes to administrative records |

Relational constraints enforce references and valid values; booking overlap triggers prevent conflicting appointments when future phases insert data directly into SQLite. See `docs/schema.sql` and `riverside/db.py`.

### Roadmap

1. **Phase 1 — Foundation:** schema, SQLite initialization and integrity checks (complete)
2. **Phase 2 — Data management:** parameterized repositories and CRUD (complete)
3. **Phase 3 — Appointments:** scheduling rules, availability, cancellation and outcomes (complete)
4. **Phase 4 — Web application:** authentication, forms, dashboards and reports
5. **Phase 5 — Final verification:** full regressions, setup guides and browser checks

Only completed phases are pushed. Git records work performed in this repository, with actual commit timestamps; it does not recreate the earlier project's development history.

> **Scope:** Synthetic demonstration data only. This is not an approved clinical or patient-record system.