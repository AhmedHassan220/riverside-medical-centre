# Phase 3 — Appointment scheduling and outcomes

This phase adds an appointment service and command-line workflows to the
Phase 1 SQLite schema and Phase 2 administrative records. No web server or
account login exists yet: both belong to Phase 4.

## Scheduling rules

- **Clinic time zone:** Europe/London; Monday–Friday, 09:00–17:00.
- **Booking starts:** exactly on 15-minute boundaries.
- **Duration:** determined by the linked service (15, 30 or 60 minutes).
- **Active records:** new appointments require an active patient, professional
  and service. All three must already exist in the database.
- **Conflict prevention:** no time overlaps for either the professional or
  the patient. SQLite triggers independently enforce this rule on inserts and
  updates, even if the application service is bypassed.
- **New bookings and reschedules:** must begin in the future; no bookings may
  extend beyond 17:00 or occur on weekends.
- **Status:** new bookings start as `scheduled`. A scheduled appointment may
  become `cancelled`, `completed` (not before its start), or `no_show`
  (not before its end). These are terminal statuses in this phase.
- **Cancellation:** releases the time slot. `completed` and `no_show`
  appointments retain their historical reservations.
- **Outcome:** only completed appointments can have an administrative outcome;
  each appointment can have at most one outcome record. Updating an outcome
  preserves that uniqueness. Optional notes and follow-up dates are validated.
- **Audit:** each successful booking, change, cancellation and outcome edit
  is recorded atomically in `audit_log`.

Availability returns possible start times for a professional/service on a day.
If a patient is provided, it also excludes that patient's other appointments.
The returned starts are not a booking guarantee: create operations recheck
availability through SQLite constraints to handle concurrent requests.

## Setup and example commands

Run from the repository root, using Python 3.10+. On Windows, install `tzdata` first with `py -3 -m pip install -r requirements.txt`, because `zoneinfo` otherwise might not find `Europe/London`. On Linux/macOS, the same installation is safe but the OS normally supplies the timezone database.

```bash
python scripts/init_db.py --database riverside.sqlite3
python -m unittest discover -s tests -v
```

First create fictional patients, professionals and services with the Phase 2
`scripts/records.py` command. See the root README. The commands below assume
their returned IDs are `1` and the chosen date is a **future weekday**.

```bash
python scripts/appointments.py --database riverside.sqlite3 available --professional 1 --service 1 --patient 1 --date 2026-12-02
python scripts/appointments.py --database riverside.sqlite3 book --patient 1 --professional 1 --service 1 --start 2026-12-02T10:00
python scripts/appointments.py --database riverside.sqlite3 list --status scheduled
python scripts/appointments.py --database riverside.sqlite3 get 1
python scripts/appointments.py --database riverside.sqlite3 reschedule 1 --start 2026-12-02T11:00
python scripts/appointments.py --database riverside.sqlite3 cancel 1
```

Replace the date with a future clinic weekday when running later and replace
the ID `1` with the value output by your installation.

After an appointment has actually started, record completion and an outcome:

```bash
python scripts/appointments.py --database riverside.sqlite3 complete 2
python scripts/appointments.py --database riverside.sqlite3 outcome 2 --text "Attended" --notes "Follow-up arranged" --follow-up 2026-12-10
python scripts/appointments.py --database riverside.sqlite3 outcome-get 2
python scripts/appointments.py --database riverside.sqlite3 outcome-edit 2 --text "Follow-up reviewed"
```

A no-show can only be marked after the appointment's end:

```bash
python scripts/appointments.py --database riverside.sqlite3 no-show 3
```

The CLI intentionally has **no authentication yet**. It is a local, synthetic
administrative demonstration and must not be exposed as a public clinical
service or used for real patient data.

## Test coverage

`tests/test_appointments.py` checks hours and date restrictions, overlapping
patients and professionals, end-of-day boundaries, cancellation and historical
status behaviour, availability windows, rescheduling, outcome uniqueness,
rollback and audit entries, and command-line workflows. All Phase 1 and Phase 2
tests remain part of the same regression suite.