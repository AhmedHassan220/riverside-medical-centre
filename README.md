# Riverside Medical Centre

A local administrative database for fictional patient, staff, service and appointment records. The application is being reconstructed in five independent development phases using Python and SQLite.

## Phase 2 — Administrative data management

The Phase 1 relational database remains intact. Phase 2 adds parameterized create/read/update/delete operations for **patients**, **professionals**, and **services**, with search, audit records, schema constraints and a command-line tool.

**The booking service, web interface and user login are not available yet.** They belong to Phases 3 and 4 respectively. Run commands only on fictional demonstration data.

### Requirements

- Python **3.10 or newer** (SQLite is included with Python)
- Git for cloning and checking version history
- No third-party Python packages for Phases 1–2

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
3. **Phase 3 — Appointments:** scheduling rules, availability, cancellation and outcomes
4. **Phase 4 — Web application:** authentication, forms, dashboards and reports
5. **Phase 5 — Final verification:** full regressions, setup guides and browser checks

Only completed phases are pushed. Git records work performed in this repository, with actual commit timestamps; it does not recreate the earlier project's development history.

> **Scope:** Synthetic demonstration data only. This is not an approved clinical or patient-record system.