# Phase 4 — Browser application and setup

**Repository:** https://github.com/AhmedHassan220/riverside-medical-centre
**Branch:** `main`
**Purpose:** Local-only administration of fictional healthcare demonstration records.

## What is available

- Login with local administrator and receptionist accounts.
- Responsive navigation, a count-based dashboard, data-entry forms and record lists.
- Patient create/edit/search/deactivate/delete; professionals and services for administrators.
- Appointments using the **existing Phase 3 service**: availability, new booking,
  rescheduling, cancellation, completion and no-show status transitions.
- Administrative outcome records and follow-up dates for completed appointments.
- Reports aggregating service usage, professional workload and appointment statuses.
- Administrator-only audit trail of record changes.
- CSRF tokens on all form posts, signed session cookies, input allowlists,
  PBKDF2 password hashes and basic login-attempt throttling.

The database remains SQLite. There is no email service, real patient registry,
hospital integration, public hosting, backups or clinical certification.

## Install from the actual GitHub repository

Clone (sign in to the authorized GitHub account when prompted):

```bash
git clone https://github.com/AhmedHassan220/riverside-medical-centre.git
cd riverside-medical-centre
```

**Windows PowerShell** (Python 3.10+ with the `py` launcher):

```powershell
.\start_windows.ps1
```

If PowerShell blocks local script execution, do not change system-wide
policy. Instead run these commands manually:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py init
.\.venv\Scripts\python.exe manage.py seed
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe -m uvicorn riverside.web:app --host 127.0.0.1 --port 8000
```

**macOS/Linux**:

```bash
bash start_unix.sh
```

Open http://127.0.0.1:8000/login. The initial admin password is generated
and displayed **once** during the first `manage.py init`. Keep it secret;
never commit it. Future invocations retain the existing account. Create
receptionist accounts using the interactive `manage.py add-user` command.

**No public server:** Launchers intentionally bind only to `127.0.0.1`.
`RIVERSIDE_SESSION_SECRET` may be configured in the environment if a
persistent signed-session key is needed; otherwise a random key is generated
on each application start. `RIVERSIDE_HTTPS=1` enables secure cookies only
when serving through HTTPS, which is not included in this local demo.

## Roles and access

| Page/operation | Administrator | Receptionist |
|---|---|---|
| Dashboard | Yes | Yes |
| Patients | Yes | Yes |
| Appointments and outcomes | Yes | Yes |
| Availability and reports | Yes | Yes |
| Professionals and services | Yes | No |
| Audit trail | Yes | No |

Only signed-in users can access application pages. All write operations use
POST with a CSRF token; unauthenticated requests redirect to login. Users
cannot change the patient linked to an existing appointment, or the
appointment linked to an existing outcome. Cancellation and other transitions
go through the Phase 3 appointment rules.

## Verify the application

Install test dependencies before running the full suite.

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

Use `.venv\Scripts\python.exe` (Windows) or `.venv/bin/python` (Unix) instead
of `python` if the system interpreter lacks dependencies.

GitHub Actions also runs the test suite for pushes to `main` and pull requests
on Windows and Ubuntu, using Python 3.11 and 3.12.

## Safety boundaries and final verification

The system is an educational prototype using synthetic examples only,
not a secure production clinical system. Phase 5 added final security,
concurrency and real Chromium-family browser smoke tests, query integrity,
performance measurements, and traceability documentation.

Read `docs/FINAL_VERIFICATION.md` and `docs/SECURITY_REVIEW.md` for
the completed evidence and explicit remaining limitations. No independent
penetration testing, full cross-browser coverage or production load testing
was performed. Do not use real patient data.
