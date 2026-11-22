# Riverside Medical Centre

A local administrative database for fictional patient, staff, service and appointment records. The application is being reconstructed in five independent development phases using Python and SQLite.

## Phase 1 — Database foundation

This checkpoint contains the seven-table relational schema, foreign keys, check and uniqueness constraints, indexes, conflict-prevention triggers, database connection helpers and integrity tests. **The web interface, booking operations and user accounts are planned for later phases; they are not available in this checkpoint.**

### Requirements

- Python **3.10 or newer** (SQLite is included with Python)
- Git for cloning and checking version history
- No third-party Python packages for this phase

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

1. **Phase 1 — Foundation:** schema, SQLite initialization and integrity checks (this commit)
2. **Phase 2 — Data management:** parameterized repositories and CRUD
3. **Phase 3 — Appointments:** scheduling rules, availability, cancellation and outcomes
4. **Phase 4 — Web application:** authentication, forms, dashboards and reports
5. **Phase 5 — Final verification:** full regressions, setup guides and browser checks

Only the completed phase is pushed on each development day. Git records the actual work carried out in this repository, not earlier development history.

> **Scope:** Synthetic demonstration data only. This is not an approved clinical or patient-record system.