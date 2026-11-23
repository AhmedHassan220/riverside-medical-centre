"""Manage fictional administrative records before the web interface exists.

Example:
    python scripts/records.py --database demo.sqlite3 create patients \
      patient_code=P-101 first_name=Alex last_name=Smith \
      email=alex@example.test phone=000 date_of_birth=1990-01-01
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from riverside.repository import EDITABLE, Repository  # noqa: E402


def parse_fields(values):
    data = {}
    for entry in values:
        if "=" not in entry:
            raise ValueError("Fields must use name=value format")
        key, value = entry.split("=", 1)
        if not key or key in data:
            raise ValueError("Field names must be unique and non-empty")
        if key in ("active", "duration_minutes"):
            try:
                value = int(value)
            except ValueError as error:
                raise ValueError(f"{key} must be an integer") from error
        data[key] = value
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Riverside Phase 2 - synthetic administrative records"
    )
    parser.add_argument(
        "--database", type=Path, default=Path("riverside.sqlite3"),
        help="Existing SQLite file (initialize it before editing records)",
    )
    parser.add_argument("action", choices=("list", "get", "create", "update", "delete"))
    parser.add_argument("entity", choices=tuple(EDITABLE))
    parser.add_argument("values", nargs="*", help="ID and/or name=value pairs")
    parser.add_argument("--search", default="", help="Filter list results")
    parser.add_argument("--limit", type=int, default=200, help="Maximum list results")
    args = parser.parse_args(argv)

    database = args.database.expanduser().resolve()
    if not database.is_file():
        parser.error(
            f"Database does not exist: {database}. Run scripts/init_db.py first."
        )

    repo = Repository(database)
    try:
        if args.action == "list":
            if args.values:
                raise ValueError("The list action accepts no record arguments")
            output = repo.list(args.entity, search=args.search, limit=args.limit)
        elif args.action == "create":
            output = {
                "id": repo.insert(args.entity, parse_fields(args.values))
            }
        else:
            if not args.values:
                raise ValueError("A numeric record ID is required")
            identifier = int(args.values[0])
            if identifier < 1:
                raise ValueError("Record ID must be positive")
            if args.action == "get":
                if len(args.values) != 1:
                    raise ValueError("Get accepts exactly one record ID")
                output = repo.get(args.entity, identifier)
                if output is None:
                    raise LookupError("Record not found")
            elif args.action == "update":
                repo.update(
                    args.entity, identifier, parse_fields(args.values[1:])
                )
                output = {"id": identifier, "updated": True}
            else:
                if len(args.values) != 1:
                    raise ValueError("Delete accepts exactly one record ID")
                repo.delete(args.entity, identifier)
                output = {"id": identifier, "deleted": True}

        print(json.dumps(output, indent=2, ensure_ascii=False))
        return 0
    except (ValueError, LookupError, sqlite3.Error) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())