"""Command-line interface for the Phase 3 appointment workflow (synthetic data).

Initialize the SQLite database with scripts/init_db.py before using this tool.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from riverside.appointments import AppointmentError, AppointmentService  # noqa: E402


def build_parser():
    parser = argparse.ArgumentParser(description="Riverside administrative appointment management")
    parser.add_argument("--database", type=Path, default=Path("riverside.sqlite3"))
    commands = parser.add_subparsers(dest="action", required=True)

    book = commands.add_parser("book", help="Book a future appointment")
    book.add_argument("--patient", type=int, required=True)
    book.add_argument("--professional", type=int, required=True)
    book.add_argument("--service", type=int, required=True)
    book.add_argument("--start", required=True, help="YYYY-MM-DDTHH:MM")

    free = commands.add_parser("available", help="List available start times")
    free.add_argument("--professional", type=int, required=True)
    free.add_argument("--service", type=int, required=True)
    free.add_argument("--date", required=True, help="YYYY-MM-DD")
    free.add_argument("--patient", type=int)

    listing = commands.add_parser("list", help="List appointments")
    listing.add_argument("--status")
    listing.add_argument("--patient", type=int)
    listing.add_argument("--professional", type=int)
    listing.add_argument("--limit", type=int, default=200)

    get = commands.add_parser("get", help="Get one appointment")
    get.add_argument("id", type=int)

    move = commands.add_parser("reschedule", help="Move an existing scheduled appointment")
    move.add_argument("id", type=int)
    move.add_argument("--start", required=True)
    move.add_argument("--professional", type=int)
    move.add_argument("--service", type=int)

    for name in ("cancel", "complete", "no-show"):
        status = commands.add_parser(name)
        status.add_argument("id", type=int)

    for name in ("outcome", "outcome-edit"):
        item = commands.add_parser(name, help="Record or update a completed appointment outcome")
        item.add_argument("id", type=int, help="Appointment ID")
        item.add_argument("--text", required=True, help="Administrative outcome")
        item.add_argument("--notes", default="")
        item.add_argument("--follow-up")

    outcome_get = commands.add_parser("outcome-get", help="Read an appointment outcome")
    outcome_get.add_argument("id", type=int)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    db = args.database.expanduser().resolve()
    if not db.is_file():
        parser.error(f"Database not found: {db}; first run scripts/init_db.py")
    service = AppointmentService(db)
    try:
        action = args.action
        if action == "book":
            result = {"id": service.book(args.patient, args.professional, args.service, args.start)}
        elif action == "available":
            result = service.availability(args.professional, args.service, args.date, args.patient)
        elif action == "list":
            result = service.list(args.status, args.patient, args.professional, args.limit)
        elif action == "get":
            result = service.get(args.id)
            if result is None:
                raise AppointmentError("Appointment not found")
        elif action == "reschedule":
            result = service.reschedule(args.id, args.start, args.professional, args.service)
        elif action in ("cancel", "complete", "no-show"):
            status = {"cancel": "cancelled", "complete": "completed", "no-show": "no_show"}[action]
            result = service.set_status(args.id, status)
        elif action == "outcome":
            result = {"id": service.record_outcome(args.id, args.text, args.notes, args.follow_up)}
        elif action == "outcome-edit":
            result = {"id": service.update_outcome(args.id, args.text, args.notes, args.follow_up)}
        else:
            result = service.get_outcome(args.id)
            if result is None:
                raise AppointmentError("Outcome not found")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (AppointmentError, sqlite3.Error) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())