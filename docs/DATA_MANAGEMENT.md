# Phase 2: Data management

This phase extends the Phase 1 SQLite schema with a data-access layer. No web
server, login credentials, or appointment booking is required to run it.

## Files

- `riverside/repository.py`: transaction-safe patient, professional, service CRUD and search
- `scripts/records.py`: command-line interface to exercise those operations
- `docs/data_queries.sql`: read-only examples of SELECT, filters, GROUP BY and EXPLAIN
- `tests/test_repository.py`: automated checks for all three entity types and failures

## Quick start

From the repository root, using Python 3.10+:

```bash
python scripts/init_db.py --database riverside.sqlite3
python scripts/records.py --database riverside.sqlite3 list patients
python -m unittest discover -s tests -v
```

To create a fictional patient:

```bash
python scripts/records.py --database riverside.sqlite3 create patients patient_code=P-100 first_name=Taylor last_name=Brook email=taylor@example.test phone=000001 date_of_birth=1990-01-01
```

The output includes an integer `id`; use it in `get`, `update`, or `delete`.
For services, `duration_minutes` must be 15, 30 or 60. For any entity,
`active` is either 1 or 0. The SQLite schema enforces required and unique
fields; operations that violate constraints return errors without partial writes.

All SQL values are bound through SQLite parameters, while editable tables and
column names are restricted to fixed lists. Every successful mutation adds an
audit record in the same transaction. Deleting referenced records is prohibited.

**Phase boundary:** appointment service logic and availability arrive in Phase 3;
authentication and the browser interface arrive in Phase 4. This tool accepts
synthetic records only and is not a production medical system.