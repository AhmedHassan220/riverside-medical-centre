# Riverside Medical Centre

A local administrative database for fictional patient, staff, service and appointment records.
The five-phase reconstruction was completed in this repository using Python,
SQLite and a local FastAPI browser interface. All dates in Git history are
actual reconstruction commit dates, not dates of original development.

## Phase 5 — Final verification

The five planned phases are complete for **local demonstration**. The final
checks include **100 automated tests**, 8 real Brave/Chromium browser smoke
steps, concurrency and security tests, SQL integrity/index evidence, and
reproducible synthetic-data performance measurements. The Windows/Linux CI
matrix on Python 3.11/3.12 must also pass for the final commit.

Review [final verification](docs/FINAL_VERIFICATION.md),
[security boundaries](docs/SECURITY_REVIEW.md),
[synthetic query timings](docs/PERFORMANCE.md), and
[requirements traceability](docs/REQUIREMENTS_TRACEABILITY.md), and
[the five-day Git history record](docs/DEVELOPMENT_HISTORY.md).

To reproduce SQL and query evidence:

```bash
python scripts/sql_evidence.py
python scripts/performance.py --samples 75
```

To run a **real headless browser** check, first install the optional browser
dependencies and Chromium, then execute the smoke script:

```bash
python -m pip install -r requirements-browser.txt
python -m playwright install chromium
python scripts/browser_smoke.py
```

Use the active virtual-environment Python if `python` lacks dependencies.
These browser tools are optional; they are **not** required to launch the app.

## Phase 4 — Local web application

The SQLite database, administrative CRUD, and Phase 3 scheduling are now
available through a **local browser interface**. Phase 4 adds account login,
administrator/receptionist permissions, patient and staff forms, appointment
booking, availability, outcomes, audit trail, and operational SQL reports.

The application is for **synthetic demonstration records only**. It is not
approved for hosting publicly or processing real clinical information.

### Start on Windows (PowerShell)

1. Install Python 3.10+ and Git.
2. Clone this private repository with an authorised GitHub account (below).
3. Open PowerShell in the cloned folder and run:

```powershell
.\start_windows.ps1
```

If local PowerShell script execution is blocked, use the manual instructions
in `docs/WEB_APPLICATION.md` instead of changing machine-wide settings.

### Start on Linux/macOS

```bash
bash start_unix.sh
```

The launch scripts create a Python virtual environment, install dependencies,
create the SQLite database if needed, and add **fictional** demo records. On
first run, the setup prints an administrator password **once**; save it.
Subsequent starts preserve existing accounts and database records.

**Open:** http://127.0.0.1:8000/login

Create a receptionist account locally (after setup):

```bash
# Linux/macOS:
.venv/bin/python manage.py add-user --username reception --role receptionist
# Windows (PowerShell):
.\.venv\Scripts\python.exe manage.py add-user --username reception --role receptionist
```

The command prompts for a new password (minimum 12 characters).
Administrator accounts manage professionals and services and view the audit
trail. Receptionists manage patients and appointments, outcomes, availability,
and reports; they cannot access administrator-only records.

For **all automated tests** after installing test dependencies:

```bash
# Linux/macOS:
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -s tests -v
# Windows: replace .venv/bin/python with .\.venv\Scripts\python.exe
```

See [Web application and setup guide](docs/WEB_APPLICATION.md).

### Requirements

- Python **3.10 or newer** (SQLite is included with Python)
- Git for cloning and checking version history
- No third-party Python packages for Phases 1–2
- Phase 4 installs the FastAPI, Uvicorn, Jinja2, session and `tzdata` dependencies through `requirements.txt`

### Download this repository

```bash
git clone https://github.com/AhmedHassan220/riverside-medical-centre.git
cd riverside-medical-centre
```

This repository is private. GitHub authentication and repository access are required.

### Initialize and verify the database (Phase 1 command-line mode)

The following commands work without web dependencies for the Phase 1 database checks. For the **full Phase 5 test suite**, install `requirements-dev.txt` and use the virtual-environment Python shown above:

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
4. **Phase 4 — Web application:** authentication, forms, dashboards and reports (complete)
5. **Phase 5 — Final verification:** security and concurrency regressions, actual browser smoke, SQL and performance evidence, setup guides (complete)

Only completed phases are pushed. Git records work performed in this repository, with actual commit timestamps; it does not recreate the earlier project's development history.

> **Scope:** Synthetic demonstration data only. This is not an approved clinical or patient-record system.