"""Local demonstration accounts with PBKDF2 password verification."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets

from .db import unit_of_work

ITERATIONS = 600_000


def hash_password(password: str) -> str:
    if not isinstance(password, str) or len(password) < 12:
        raise ValueError("Password must contain at least 12 characters")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt, expected = stored.split("$")
        number = int(iterations)
        if scheme != "pbkdf2_sha256" or not 100_000 <= number <= 2_000_000:
            return False
        candidate = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt), number
        )
        return hmac.compare_digest(candidate, bytes.fromhex(expected))
    except (AttributeError, TypeError, ValueError):
        return False


def create_user(path, username: str, password: str, role="receptionist"):
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{3,40}", username):
        raise ValueError("Username must be 3-40 letters, numbers, dots, - or _")
    if role not in ("admin", "receptionist"):
        raise ValueError("Role must be admin or receptionist")
    hashed = hash_password(password)
    with unit_of_work(path) as con:
        cursor = con.execute(
            "INSERT INTO users (username,password_hash,role) VALUES (?,?,?)",
            (username, hashed, role),
        )
        return cursor.lastrowid


def user_by_name(path, username):
    with unit_of_work(path) as con:
        row = con.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        return dict(row) if row else None


def active_user_by_id(path, identifier):
    with unit_of_work(path) as con:
        row = con.execute(
            "SELECT id,username,role,active FROM users WHERE id=? AND active=1",
            (identifier,),
        ).fetchone()
        return dict(row) if row else None
