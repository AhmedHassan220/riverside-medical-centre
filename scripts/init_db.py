"""Create or inspect the local Riverside SQLite database (standard library only)."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

# Support invocation from the repository root: python scripts/init_db.py
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from riverside.db import connect, initialize  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Riverside SQLite database setup")
    parser.add_argument("--database", type=Path, default=Path("riverside.sqlite3"))
    parser.add_argument("--check", action="store_true", help="only verify an existing database")
    args = parser.parse_args()
    path = args.database.expanduser().resolve()

    if args.check and not path.is_file():
        print(f"Database not found: {path}", file=sys.stderr)
        return 1

    if not args.check:
        path.parent.mkdir(parents=True, exist_ok=True)
        initialize(path)
        print(f"Database ready: {path}")

    with connect(path) as con:
        integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
        foreign_keys = con.execute("PRAGMA foreign_keys").fetchone()[0]
        violations = con.execute("PRAGMA foreign_key_check").fetchall()
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]

    required = {"patients", "professionals", "services", "appointments", "appointment_records", "users", "audit_log"}
    ok = integrity == "ok" and foreign_keys == 1 and not violations and required.issubset(tables)
    print(f"Integrity: {integrity}; foreign keys enabled: {bool(foreign_keys)}; violations: {len(violations)}")
    print("Tables: " + ", ".join(tables))
    if not ok:
        print("Database verification failed", file=sys.stderr)
        return 1
    print("Phase 1 database verification: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
