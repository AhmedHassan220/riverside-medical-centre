# Five-phase feature and verification traceability

This is an internal map to the **five-phase Riverside reconstruction plan**,
not a claim to reproduce an external academic assignment brief. The marking
rubric and any requested report/presentation must be checked separately.

| Phase / requirement | Implemented artifact | Evidence |
|---|---|---|
| 1 — SQLite schema, seven related tables | `riverside/db.py`, `docs/schema.sql` | `tests/test_schema.py`, `scripts/sql_evidence.py` |
| 1 — FK/uniqueness/check constraints and indexes | SQLite constraints, triggers and indexes | Schema tests, SQL integrity and EXPLAIN output |
| 2 — Patient, professional and service CRUD | `riverside/repository.py`, `scripts/records.py` | `tests/test_repository.py` |
| 2 — Queries and change audit | `docs/data_queries.sql`, `audit_log` | CRUD/audit tests |
| 3 — Booking hours, duration, conflicts | `riverside/appointments.py` | `tests/test_appointments.py`, `tests/test_concurrency.py` |
| 3 — Availability and cancellation | Appointment service and CLI | Scheduling tests, real browser smoke |
| 3 — Completed outcomes and follow-up | Appointment service | Outcome/uniqueness tests |
| 4 — Login and two authorization roles | `riverside/auth.py`, `riverside/web.py` | Web and security tests |
| 4 — Forms, dashboards, availability and reports | `templates/`, `static/`, `riverside/reports.py` | 15 web-route tests and 8 browser smoke steps |
| 4 — Windows/Linux setup | `start_windows.ps1`, `start_unix.sh`, README | Local clean setup, GitHub Actions |
| 5 — Security boundaries / error cases | Existing controls and security regression tests | `tests/test_security.py`, `docs/SECURITY_REVIEW.md` |
| 5 — SQL + performance evidence | `scripts/sql_evidence.py`, `scripts/performance.py` | `docs/PERFORMANCE.md`, `docs/FINAL_VERIFICATION.md` |
| 5 — Release verification and instructions | README, final verification, CI | 100 local tests; latest GitHub Actions run |

## Final acceptance criteria

- Git history is genuine and additive; no old history imported: **yes**.
- All five planned functional phases are implemented and documented: **yes**.
- Local automated regression suite: **100 tests passing on the test workstation**.
- Real Chromium-family browser end-to-end smoke: **8 checks passed**.
- SQL integrity, joins and index-use evidence: **verified on synthetic data**.
- Windows/Linux CI matrix: **inspect latest run for independent status**.
- Production clinical readiness: **not claimed**.
- External academic marking brief/required deliverables: **not independently
  confirmed by this internal traceability file**.
