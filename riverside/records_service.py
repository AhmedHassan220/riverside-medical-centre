"""Input validation for the three Phase 2 administrative record types."""
from __future__ import annotations

from datetime import date
from email.utils import parseaddr
import re
import sqlite3

from .repository import EDITABLE, Repository


class RecordError(ValueError):
    """A rejected administrative form."""


def required(value, label, maximum=100):
    value = str(value or "").strip()
    if not value or len(value) > maximum:
        raise RecordError(f"{label} must contain 1-{maximum} characters")
    return value


def code(value, label):
    result = required(value, label, 20).upper()
    if not re.fullmatch(r"[A-Z0-9-]{2,20}", result):
        raise RecordError(f"{label} must use 2-20 letters, digits or hyphens")
    return result


def is_active(value):
    if str(value).lower() not in ("0", "1", "true", "false"):
        raise RecordError("Active must be yes or no")
    return int(str(value).lower() in ("1", "true"))


def validate(entity, data):
    if entity not in EDITABLE:
        raise RecordError("Unknown record type")
    unknown = set(data) - set(EDITABLE[entity])
    if unknown:
        raise RecordError("Unknown field: " + ", ".join(sorted(unknown)))
    result = dict(data)
    if entity == "patients":
        result["patient_code"] = code(data.get("patient_code"), "Patient code")
        result["first_name"] = required(data.get("first_name"), "First name", 60)
        result["last_name"] = required(data.get("last_name"), "Last name", 60)
        email = required(data.get("email"), "Email", 150)
        if parseaddr(email)[1] != email or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise RecordError("Enter a valid email address")
        result["email"] = email.lower()
        phone = required(data.get("phone"), "Phone", 25)
        if not re.fullmatch(r"[+0-9() .-]{7,25}", phone):
            raise RecordError("Enter a valid phone number")
        result["phone"] = phone
        try:
            dob = date.fromisoformat(str(data.get("date_of_birth")))
        except ValueError as exc:
            raise RecordError("Date of birth must use YYYY-MM-DD") from exc
        if not date(1900, 1, 1) <= dob < date.today():
            raise RecordError("Date of birth must be after 1899 and in the past")
        result["date_of_birth"] = dob.isoformat()
        result["active"] = is_active(data.get("active", 1))
    elif entity == "professionals":
        result["staff_code"] = code(data.get("staff_code"), "Staff code")
        for field, label in (
            ("full_name", "Full name"), ("role", "Professional role"),
            ("specialism", "Specialism")
        ):
            result[field] = required(data.get(field), label)
        result["active"] = is_active(data.get("active", 1))
    else:
        result["service_code"] = code(data.get("service_code"), "Service code")
        result["name"] = required(data.get("name"), "Service name")
        desc = str(data.get("description") or "").strip()
        if len(desc) > 300:
            raise RecordError("Description must be 300 characters or fewer")
        result["description"] = desc
        try:
            duration = int(data.get("duration_minutes"))
        except (TypeError, ValueError) as exc:
            raise RecordError("Duration must be 15, 30, or 60") from exc
        if duration not in (15, 30, 60):
            raise RecordError("Duration must be 15, 30, or 60")
        result["duration_minutes"] = duration
        result["active"] = is_active(data.get("active", 1))
    return result


class RecordsService:
    def __init__(self, repository: Repository):
        self.repo = repository

    def save(self, entity, data, identifier=None, actor_id=None):
        previous = self.repo.get(entity, identifier) if identifier is not None else None
        if identifier is not None and previous is None:
            raise RecordError("Record not found")
        merged = {field: previous[field] for field in EDITABLE[entity]} if previous else {}
        merged.update(data)
        cleaned = validate(entity, merged)
        try:
            if identifier is None:
                return self.repo.insert(entity, cleaned, actor_id)
            self.repo.update(entity, identifier, cleaned, actor_id)
            return identifier
        except sqlite3.IntegrityError as exc:
            raise RecordError(f"Record conflicts with existing or referenced data: {exc}") from exc

    def remove(self, entity, identifier, actor_id=None):
        try:
            self.repo.delete(entity, identifier, actor_id)
        except sqlite3.IntegrityError as exc:
            raise RecordError("This record is referenced; set it inactive instead") from exc
        except LookupError as exc:
            raise RecordError("Record not found") from exc
