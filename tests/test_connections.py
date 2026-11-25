"""Database connection cleanup behaviour required on Windows."""
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from riverside.db import connect, initialize


class ConnectionLifecycleTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="riverside_connect_")
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "test.sqlite3"
        initialize(self.db)

    def test_context_exit_releases_connection(self):
        with connect(self.db) as connection:
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")
        # On Windows this deletion fails when a connection remains open.
        self.db.unlink()
        self.assertFalse(self.db.exists())

    def test_error_rolls_back_and_releases_connection(self):
        with self.assertRaisesRegex(RuntimeError, "rollback"):
            with connect(self.db) as connection:
                connection.execute(
                    "INSERT INTO patients(patient_code,first_name,last_name,email,phone,date_of_birth) "
                    "VALUES('T1','Taylor','Brook','taylor@example.test','0000000','1990-01-01')"
                )
                raise RuntimeError("rollback")
        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")
        with connect(self.db) as another:
            self.assertEqual(
                another.execute("SELECT COUNT(*) FROM patients").fetchone()[0], 0
            )


if __name__ == "__main__":
    unittest.main()
