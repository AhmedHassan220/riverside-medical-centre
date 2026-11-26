# Phase 5 — Final verification evidence

**Date:** 26 November 2026 (commit timestamps are recorded by GitHub).
**Repository:** `AhmedHassan220/riverside-medical-centre`
**Branch:** `main`
**Scope:** Local-only synthetic-data administrative demonstration.

## Verification summary

| Area | Evidence / result |
|---|---|
| Original Phases 1–4 | 39 tracked files matched the previous `main` tree before Phase 5 changes |
| Database integrity | `PRAGMA integrity_check` = `ok`; `PRAGMA foreign_key_check` = 0 violations |
| Unit / integration regressions | 100 tests passed locally (Python 3.12/Linux; `unittest discover`) |
| Real browser | 8 complete headless Brave/Chromium UI smoke steps passed |
| Concurrent booking | 2 parallel conflict tests passed; one winning booking per conflicting slot |
| SQL requirements | 7 tables, FK relationships, multi-table JOIN, grouped aggregates, and index query plan verified |
| Performance | Synthetic database: 400 patients, 24 professionals, 1,200 appointments; 75 samples per query (see `PERFORMANCE.md`) |
| OS / Python compatibility | GitHub Actions matrix runs Ubuntu and Windows on Python 3.11/3.12 (check latest run for actual result) |

These figures are from actual local commands, not inferred from source code.
The GitHub Actions job is the independent check of committed code after a push.

## Reproduce

From repository root, in an isolated Python 3.10+ virtual environment with
`requirements-dev.txt` installed:

```bash
python -m unittest discover -s tests -v
python scripts/sql_evidence.py
python scripts/performance.py --samples 75
python manage.py check
```

`manage.py check` requires an initialized local database; start with
`python manage.py init` if there isn't one. This writes an administrator
password to your terminal once. Never record that password in evidence.

For a **real browser** rather than HTTP-only route tests:

```bash
python -m pip install -r requirements-browser.txt
python -m playwright install chromium
python scripts/browser_smoke.py
```

You may instead use an installed Brave/Chromium executable by setting
`RIVERSIDE_BROWSER_BIN` to its absolute path. The browser script creates
a temporary database, runs a localhost server, exercises the interface,
and destroys the synthetic data afterward.

## Browser smoke journeys tested

1. Render login screen in headless Brave.
2. Authenticate administrator; render dashboard.
3. Create a fictional patient and confirm database persistence.
4. Search for professional/service availability on a future weekday.
5. Book a future appointment through the HTML form and verify persistence.
6. Display reports and administrator audit history.
7. Sign in as receptionist and confirm administrator routes are forbidden.
8. Render login at a mobile-sized viewport (390 × 844).

**Limitations:** This is a single real Chromium-family browser, not a
Safari/Firefox/Edge compatibility certificate or accessibility audit.
The mobile check confirms rendering, not full responsive design validation.

## Full regression coverage

- 13 relational schema/integrity tests (Phase 1).
- 19 records/CRUD/audit tests (Phase 2).
- 37 appointment/scheduling/outcome tests (Phase 3).
- 15 FastAPI form/role workflow tests (Phase 4).
- 2 SQLite connection lifecycle tests (Phase 4 Windows correction).
- 12 login, authorization, CSRF, session and security-header tests (Phase 5).
- 2 concurrent booking conflict tests (Phase 5).

**Total:** 100 tests.

The above tests verify their named paths, not every possible misuse or
deployment configuration. See `SECURITY_REVIEW.md` for residual risks.

## Change-history integrity

The repository contains actual sequential commits beginning on
22 November 2026 and continuing through the Phase 5 commit on
26 November 2026. Earlier histories were not imported or backdated.
The commit sequence documents a reconstruction in this repository;
it is not evidence that the earlier code was first developed on these dates.

## Release decision

**Eligible for local demonstration using fictional records.**
**Not eligible for production healthcare use.**

Before formal academic submission, compare the specific submission brief
and marking rubric against `REQUIREMENTS_TRACEABILITY.md`; those original
documents are not bundled in the repository. Test logs and screenshots are
evidence of software behaviour, not independent academic authorship.
