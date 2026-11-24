"""Phase 3 appointment scheduling and administrative outcome rules.

Clinic hours are Monday–Friday, 09:00–17:00, Europe/London.
All values are parameterized; SQLite triggers remain a second line of defence
against overlapping appointments.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
import sqlite3
from zoneinfo import ZoneInfo

from .db import unit_of_work

STATUSES = ("scheduled", "completed", "cancelled", "no_show")
START = time(9, 0)
CLOSE = time(17, 0)
STEP = timedelta(minutes=15)


class AppointmentError(ValueError):
    """An invalid booking, workflow change, or missing related record."""


def clinic_now() -> datetime:
    """The administrative clinic's local wall-clock time (not server time)."""
    return datetime.now(ZoneInfo("Europe/London")).replace(tzinfo=None)


def _id(value, label="Record"):
    if isinstance(value, bool):
        raise AppointmentError(f"{label} ID must be a positive integer")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise AppointmentError(f"{label} ID must be a positive integer") from exc
    if result < 1 or str(result) != str(value).strip():
        raise AppointmentError(f"{label} ID must be a positive integer")
    return result


def _day(value):
    try:
        text = str(value)
        parsed = date.fromisoformat(text)
        if parsed.isoformat() != text:
            raise ValueError
        return parsed
    except (TypeError, ValueError) as exc:
        raise AppointmentError("Date must use YYYY-MM-DD") from exc


def _time(value):
    try:
        text = str(value)
        parsed = datetime.strptime(text, "%Y-%m-%dT%H:%M")
        if parsed.strftime("%Y-%m-%dT%H:%M") != text:
            raise ValueError
        return parsed
    except (TypeError, ValueError) as exc:
        raise AppointmentError("Start time must use YYYY-MM-DDTHH:MM") from exc


def _clean(value, name, maximum, required=True):
    text = "" if value is None else str(value).strip()
    if (required and not text) or len(text) > maximum:
        raise AppointmentError(f"{name} must contain {1 if required else 0}–{maximum} characters")
    return text


class AppointmentService:
    """Scheduling and outcome operations that compose Phase 1 and Phase 2."""

    def __init__(self, path, clock=None):
        self.path = path
        self.clock = clock or clinic_now

    @staticmethod
    def _audit(con, actor_id, action, entity, record_id):
        con.execute(
            "INSERT INTO audit_log(user_id,action,entity,entity_id) VALUES (?,?,?,?)",
            (actor_id, action, entity, record_id),
        )

    @staticmethod
    def _require(con, table, identifier, active=False):
        if table not in ("patients", "professionals", "services", "appointments"):
            raise AppointmentError("Invalid record type")
        identifier = _id(identifier, table.title())
        row = con.execute(f"SELECT * FROM {table} WHERE id=?", (identifier,)).fetchone()
        if row is None:
            raise AppointmentError(f"{table.title()} record not found")
        if active and not row["active"]:
            raise AppointmentError(f"{table.title()} record is inactive")
        return row

    def _window(self, start_at, duration, future=True):
        begin = _time(start_at)
        finish = begin + timedelta(minutes=duration)
        if (
            begin.weekday() >= 5
            or begin.time() < START
            or begin.minute % 15 != 0
            or begin.second != 0
            or finish.date() != begin.date()
            or finish.time() > CLOSE
        ):
            raise AppointmentError(
                "Bookings must be Monday–Friday, start on 15-minute boundaries, "
                "and finish between 09:00 and 17:00 Europe/London"
            )
        if future and begin <= self.clock():
            raise AppointmentError("New or rescheduled appointments must start in the future")
        return begin.strftime("%Y-%m-%dT%H:%M"), finish.strftime("%Y-%m-%dT%H:%M")

    def book(self, patient_id, professional_id, service_id, start_at, actor_id=None):
        with unit_of_work(self.path) as con:
            patient = self._require(con, "patients", patient_id, active=True)
            staff = self._require(con, "professionals", professional_id, active=True)
            service = self._require(con, "services", service_id, active=True)
            start, end = self._window(start_at, service["duration_minutes"])
            try:
                cursor = con.execute(
                    "INSERT INTO appointments(patient_id,professional_id,service_id,"
                    "start_at,end_at,status) VALUES(?,?,?,?,?,'scheduled')",
                    (patient["id"], staff["id"], service["id"], start, end),
                )
            except sqlite3.IntegrityError as exc:
                raise AppointmentError(f"Appointment conflict or invalid record: {exc}") from exc
            identifier = cursor.lastrowid
            self._audit(con, actor_id, "create", "appointments", identifier)
            return identifier

    def get(self, appointment_id):
        with unit_of_work(self.path) as con:
            row = con.execute(
                "SELECT * FROM appointments WHERE id=?", (_id(appointment_id),)
            ).fetchone()
            return dict(row) if row is not None else None

    def list(self, status=None, patient_id=None, professional_id=None, limit=200):
        if status is not None and status not in STATUSES:
            raise AppointmentError("Invalid appointment status")
        if type(limit) is not int or limit < 1:
            raise AppointmentError("Limit must be a positive integer")
        filters, parameters = [], []
        if status is not None:
            filters.append("status=?")
            parameters.append(status)
        if patient_id is not None:
            filters.append("patient_id=?")
            parameters.append(_id(patient_id, "Patient"))
        if professional_id is not None:
            filters.append("professional_id=?")
            parameters.append(_id(professional_id, "Professional"))
        where = " WHERE " + " AND ".join(filters) if filters else ""
        statement = "SELECT * FROM appointments" + where + " ORDER BY start_at DESC, id DESC LIMIT ?"
        with unit_of_work(self.path) as con:
            return [dict(row) for row in con.execute(statement, (*parameters, min(limit, 1000)))]

    def reschedule(self, appointment_id, start_at, professional_id=None, service_id=None, actor_id=None):
        with unit_of_work(self.path) as con:
            previous = self._require(con, "appointments", appointment_id)
            if previous["status"] != "scheduled":
                raise AppointmentError("Only scheduled appointments can be rescheduled")
            staff_id = previous["professional_id"] if professional_id is None else _id(professional_id, "Professional")
            service_id = previous["service_id"] if service_id is None else _id(service_id, "Service")
            # Existing assignments are retained if deactivated after initial booking.
            staff = self._require(con, "professionals", staff_id, active=staff_id != previous["professional_id"])
            service = self._require(con, "services", service_id, active=service_id != previous["service_id"])
            start, end = self._window(start_at, service["duration_minutes"])
            try:
                con.execute(
                    "UPDATE appointments SET professional_id=?, service_id=?, start_at=?, end_at=? WHERE id=?",
                    (staff["id"], service["id"], start, end, previous["id"]),
                )
            except sqlite3.IntegrityError as exc:
                raise AppointmentError(f"Appointment conflict or invalid record: {exc}") from exc
            self._audit(con, actor_id, "reschedule", "appointments", previous["id"])
            return dict(con.execute("SELECT * FROM appointments WHERE id=?", (previous["id"],)).fetchone())

    def set_status(self, appointment_id, status, actor_id=None):
        if status not in ("cancelled", "completed", "no_show"):
            raise AppointmentError("Allowed actions: cancel, complete, or mark no-show")
        with unit_of_work(self.path) as con:
            previous = self._require(con, "appointments", appointment_id)
            if previous["status"] != "scheduled":
                raise AppointmentError("Only scheduled appointments may change status")
            now = self.clock()
            if status == "completed" and _time(previous["start_at"]) > now:
                raise AppointmentError("Cannot complete an appointment before its start")
            if status == "no_show" and _time(previous["end_at"]) > now:
                raise AppointmentError("Cannot mark a no-show before its end")
            con.execute("UPDATE appointments SET status=? WHERE id=?", (status, previous["id"]))
            self._audit(con, actor_id, status, "appointments", previous["id"])
            return dict(con.execute("SELECT * FROM appointments WHERE id=?", (previous["id"],)).fetchone())

    def availability(self, professional_id, service_id, day, patient_id=None):
        target = _day(day)
        if target.weekday() >= 5:
            return []
        with unit_of_work(self.path) as con:
            staff = self._require(con, "professionals", professional_id, active=True)
            service = self._require(con, "services", service_id, active=True)
            patient = self._require(con, "patients", patient_id, active=True) if patient_id is not None else None
            duration = timedelta(minutes=service["duration_minutes"])
            rows = con.execute(
                "SELECT patient_id, professional_id, start_at, end_at "
                "FROM appointments WHERE status!='cancelled' "
                "AND start_at < ? AND end_at > ?",
                (f"{target.isoformat()}T17:00", f"{target.isoformat()}T09:00"),
            ).fetchall()
            slots = []
            cursor = datetime.combine(target, START)
            deadline = datetime.combine(target, CLOSE)
            while cursor + duration <= deadline:
                finish = cursor + duration
                occupied = any(
                    cursor < _time(row["end_at"]) and finish > _time(row["start_at"])
                    and (row["professional_id"] == staff["id"] or
                         (patient is not None and row["patient_id"] == patient["id"]))
                    for row in rows
                )
                if cursor > self.clock() and not occupied:
                    slots.append(cursor.strftime("%Y-%m-%dT%H:%M"))
                cursor += STEP
            return slots

    @staticmethod
    def _outcome_fields(outcome, administrative_notes="", follow_up_date=None):
        clean = {
            "outcome": _clean(outcome, "Outcome", 160),
            "administrative_notes": _clean(administrative_notes, "Notes", 600, required=False),
            "follow_up_date": _day(follow_up_date).isoformat() if follow_up_date not in (None, "") else None,
        }
        return clean

    def record_outcome(self, appointment_id, outcome, administrative_notes="", follow_up_date=None, actor_id=None):
        data = self._outcome_fields(outcome, administrative_notes, follow_up_date)
        with unit_of_work(self.path) as con:
            appointment = self._require(con, "appointments", appointment_id)
            if appointment["status"] != "completed":
                raise AppointmentError("Outcome records require a completed appointment")
            try:
                cursor = con.execute(
                    "INSERT INTO appointment_records(appointment_id,outcome,administrative_notes,follow_up_date) "
                    "VALUES(?,?,?,?)",
                    (appointment["id"], data["outcome"], data["administrative_notes"], data["follow_up_date"]),
                )
            except sqlite3.IntegrityError as exc:
                raise AppointmentError("An outcome already exists for this appointment") from exc
            self._audit(con, actor_id, "create", "appointment_records", cursor.lastrowid)
            return cursor.lastrowid

    def get_outcome(self, appointment_id):
        with unit_of_work(self.path) as con:
            row = con.execute(
                "SELECT * FROM appointment_records WHERE appointment_id=?", (_id(appointment_id),)
            ).fetchone()
            return dict(row) if row is not None else None

    def update_outcome(self, appointment_id, outcome, administrative_notes="", follow_up_date=None, actor_id=None):
        data = self._outcome_fields(outcome, administrative_notes, follow_up_date)
        with unit_of_work(self.path) as con:
            previous = con.execute(
                "SELECT * FROM appointment_records WHERE appointment_id=?", (_id(appointment_id),)
            ).fetchone()
            if previous is None:
                raise AppointmentError("Outcome record not found")
            con.execute(
                "UPDATE appointment_records SET outcome=?, administrative_notes=?, follow_up_date=? WHERE id=?",
                (data["outcome"], data["administrative_notes"], data["follow_up_date"], previous["id"]),
            )
            self._audit(con, actor_id, "update", "appointment_records", previous["id"])
            return previous["id"]