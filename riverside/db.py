"""SQLite persistence layer; all SQL connections enable integrity checks."""
from __future__ import annotations
from contextlib import contextmanager
from pathlib import Path
import sqlite3

DEFAULT_DATABASE = Path(__file__).resolve().parents[1] / 'riverside.sqlite3'

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS patients (
 id INTEGER PRIMARY KEY, patient_code TEXT NOT NULL UNIQUE,
 first_name TEXT NOT NULL, last_name TEXT NOT NULL,
 email TEXT NOT NULL, phone TEXT NOT NULL, date_of_birth TEXT NOT NULL,
 registered_on TEXT NOT NULL DEFAULT (date('now')),
 active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
 CHECK(length(trim(first_name)) > 0 AND length(trim(last_name)) > 0)
);
CREATE TABLE IF NOT EXISTS professionals (
 id INTEGER PRIMARY KEY, staff_code TEXT NOT NULL UNIQUE,
 full_name TEXT NOT NULL, role TEXT NOT NULL, specialism TEXT NOT NULL,
 active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1))
);
CREATE TABLE IF NOT EXISTS services (
 id INTEGER PRIMARY KEY, service_code TEXT NOT NULL UNIQUE,
 name TEXT NOT NULL UNIQUE, duration_minutes INTEGER NOT NULL
   CHECK(duration_minutes IN (15,30,60)),
 description TEXT NOT NULL DEFAULT '',
 active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1))
);
CREATE TABLE IF NOT EXISTS appointments (
 id INTEGER PRIMARY KEY,
 patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE RESTRICT,
 professional_id INTEGER NOT NULL REFERENCES professionals(id) ON DELETE RESTRICT,
 service_id INTEGER NOT NULL REFERENCES services(id) ON DELETE RESTRICT,
 start_at TEXT NOT NULL, end_at TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'scheduled'
   CHECK(status IN ('scheduled','completed','cancelled','no_show')),
 created_at TEXT NOT NULL DEFAULT (datetime('now')),
 CHECK(end_at > start_at),
 CHECK(length(start_at)=16 AND length(end_at)=16)
);
CREATE TABLE IF NOT EXISTS appointment_records (
 id INTEGER PRIMARY KEY,
 appointment_id INTEGER NOT NULL UNIQUE REFERENCES appointments(id) ON DELETE RESTRICT,
 outcome TEXT NOT NULL CHECK(length(trim(outcome))>0),
 administrative_notes TEXT NOT NULL DEFAULT '',
 follow_up_date TEXT,
 recorded_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE,
 password_hash TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('admin','receptionist')),
 active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1))
);
CREATE TABLE IF NOT EXISTS audit_log (
 id INTEGER PRIMARY KEY,
 user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
 action TEXT NOT NULL, entity TEXT NOT NULL, entity_id INTEGER,
 logged_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_appointments_professional_time
 ON appointments(professional_id, start_at, end_at);
CREATE INDEX IF NOT EXISTS idx_appointments_patient_time
 ON appointments(patient_id, start_at, end_at);
CREATE INDEX IF NOT EXISTS idx_appointments_status_time ON appointments(status,start_at);
CREATE INDEX IF NOT EXISTS idx_appointments_service ON appointments(service_id);
CREATE INDEX IF NOT EXISTS idx_patients_name ON patients(last_name,first_name);
CREATE INDEX IF NOT EXISTS idx_audit_recent ON audit_log(logged_at DESC);
-- Prevent bypassing the business layer with a conflicting SQL insert/update.
CREATE TRIGGER IF NOT EXISTS appt_no_overlap_insert BEFORE INSERT ON appointments
 WHEN NEW.status != 'cancelled'
 BEGIN
  SELECT RAISE(ABORT, 'professional appointment conflict')
  WHERE EXISTS(SELECT 1 FROM appointments a
   WHERE a.professional_id=NEW.professional_id AND a.status != 'cancelled'
    AND NEW.start_at<a.end_at AND NEW.end_at>a.start_at);
  SELECT RAISE(ABORT, 'patient appointment conflict')
  WHERE EXISTS(SELECT 1 FROM appointments a
   WHERE a.patient_id=NEW.patient_id AND a.status != 'cancelled'
    AND NEW.start_at<a.end_at AND NEW.end_at>a.start_at);
 END;
CREATE TRIGGER IF NOT EXISTS appt_no_overlap_update BEFORE UPDATE OF
 patient_id,professional_id,start_at,end_at,status ON appointments
 WHEN NEW.status != 'cancelled'
 BEGIN
  SELECT RAISE(ABORT, 'professional appointment conflict')
  WHERE EXISTS(SELECT 1 FROM appointments a
   WHERE a.id != NEW.id AND a.professional_id=NEW.professional_id AND a.status != 'cancelled'
    AND NEW.start_at<a.end_at AND NEW.end_at>a.start_at);
  SELECT RAISE(ABORT, 'patient appointment conflict')
  WHERE EXISTS(SELECT 1 FROM appointments a
   WHERE a.id != NEW.id AND a.patient_id=NEW.patient_id AND a.status != 'cancelled'
    AND NEW.start_at<a.end_at AND NEW.end_at>a.start_at);
 END;
"""


class ManagedConnection(sqlite3.Connection):
    """Close connections on context exit, including on Windows.

    sqlite3.Connection's built-in context manager commits/rolls back but does
    NOT close the file handle, which prevents Windows from deleting temporary
    SQLite databases during teardown.
    """

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def connect(path: str | Path = DEFAULT_DATABASE) -> sqlite3.Connection:
    connection = sqlite3.connect(str(path), timeout=10, factory=ManagedConnection)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys=ON')
    connection.execute('PRAGMA busy_timeout=5000')
    return connection


@contextmanager
def unit_of_work(path: str | Path = DEFAULT_DATABASE):
    """Commit successful changes; rollback on any exception."""
    con = connect(path)
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def initialize(path: str | Path = DEFAULT_DATABASE):
    with unit_of_work(path) as con:
        con.executescript(SCHEMA)
        problems = con.execute('PRAGMA integrity_check').fetchone()[0]
        if problems != 'ok':
            raise RuntimeError(f'SQLite integrity check failed: {problems}')
