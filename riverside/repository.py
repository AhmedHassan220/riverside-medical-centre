"""Database operations for patient, professional and service administration.

All user-supplied values are bound parameters. SQL identifiers come only
from fixed, reviewed allowlists, never directly from external input.
Appointment and authentication operations are added in later phases.
"""
from __future__ import annotations

from .db import unit_of_work

EDITABLE = {
    "patients": (
        "patient_code", "first_name", "last_name",
        "email", "phone", "date_of_birth", "active",
    ),
    "professionals": (
        "staff_code", "full_name", "role", "specialism", "active",
    ),
    "services": (
        "service_code", "name", "duration_minutes", "description", "active",
    ),
}

SEARCHABLE = {
    "patients": ("patient_code", "first_name", "last_name", "email", "phone"),
    "professionals": ("staff_code", "full_name", "role", "specialism"),
    "services": ("service_code", "name", "description"),
}


class Repository:
    """Small, transaction-safe SQLite repository for administrative records."""

    def __init__(self, path):
        self.path = path

    @staticmethod
    def _validate_entity(entity):
        if entity not in EDITABLE:
            raise ValueError("Invalid administrative entity")

    @classmethod
    def _validate_fields(cls, entity, data):
        cls._validate_entity(entity)
        if not isinstance(data, dict) or not data:
            raise ValueError("At least one editable field is required")
        if set(data) - set(EDITABLE[entity]):
            raise ValueError("Unknown or protected field")

    @staticmethod
    def _audit(connection, actor_id, action, entity, record_id):
        connection.execute(
            "INSERT INTO audit_log(user_id,action,entity,entity_id) "
            "VALUES(?,?,?,?)",
            (actor_id, action, entity, record_id),
        )

    def list(self, entity, search="", limit=200):
        self._validate_entity(entity)
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("Limit must be a positive integer")
        limit = min(limit, 1000)
        columns = SEARCHABLE[entity]
        params = []
        where = ""
        if search:
            where = " WHERE (" + " OR ".join(
                f"{column} LIKE ?" for column in columns
            ) + ")"
            params = [f"%{search}%"] * len(columns)
        statement = f"SELECT * FROM {entity}{where} ORDER BY id DESC LIMIT ?"
        with unit_of_work(self.path) as connection:
            return [
                dict(row)
                for row in connection.execute(statement, (*params, limit))
            ]

    def get(self, entity, identifier):
        self._validate_entity(entity)
        with unit_of_work(self.path) as connection:
            row = connection.execute(
                f"SELECT * FROM {entity} WHERE id=?", (identifier,)
            ).fetchone()
            return dict(row) if row is not None else None

    def insert(self, entity, data, actor_id=None):
        self._validate_fields(entity, data)
        columns = list(data)
        fields = ",".join(columns)
        placeholders = ",".join("?" for _ in columns)
        statement = f"INSERT INTO {entity} ({fields}) VALUES ({placeholders})"
        with unit_of_work(self.path) as connection:
            cursor = connection.execute(
                statement, [data[field] for field in columns]
            )
            record_id = cursor.lastrowid
            self._audit(connection, actor_id, "create", entity, record_id)
            return record_id

    def update(self, entity, identifier, data, actor_id=None):
        self._validate_fields(entity, data)
        assignments = ",".join(f"{field}=?" for field in data)
        with unit_of_work(self.path) as connection:
            cursor = connection.execute(
                f"UPDATE {entity} SET {assignments} WHERE id=?",
                (*data.values(), identifier),
            )
            if cursor.rowcount == 0:
                raise LookupError("Record not found")
            self._audit(connection, actor_id, "update", entity, identifier)

    def delete(self, entity, identifier, actor_id=None):
        self._validate_entity(entity)
        with unit_of_work(self.path) as connection:
            cursor = connection.execute(
                f"DELETE FROM {entity} WHERE id=?", (identifier,)
            )
            if cursor.rowcount == 0:
                raise LookupError("Record not found")
            self._audit(connection, actor_id, "delete", entity, identifier)

    def audit_recent(self, limit=100):
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("Limit must be a positive integer")
        with unit_of_work(self.path) as connection:
            return [
                dict(row)
                for row in connection.execute(
                    "SELECT id,user_id,action,entity,entity_id,logged_at "
                    "FROM audit_log ORDER BY id DESC LIMIT ?",
                    (min(limit, 1000),),
                )
            ]