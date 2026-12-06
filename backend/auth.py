"""Authentication, session management, and Role-Based Access Control (RBAC)."""
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Optional

from .db import hash_password, verify_password

SESSION_TTL_HOURS = 24


def create_session(conn: sqlite3.Connection, user_id: int, remember_me: bool = False) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    hours = 24 * 14 if remember_me else SESSION_TTL_HOURS
    expires = now + timedelta(hours=hours)
    conn.execute(
        "INSERT INTO sessions (token, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
        (token, user_id, expires.isoformat(), now.isoformat()),
    )
    conn.execute("UPDATE users SET last_login = ? WHERE id = ?", (now.isoformat(), user_id))
    conn.commit()
    return token


def authenticate_user(conn: sqlite3.Connection, email: str, password: str, remember_me: bool = False) -> Optional[dict]:
    row = conn.execute(
        "SELECT id, name, email, password_hash, role, department, status FROM users WHERE LOWER(email) = LOWER(?)",
        (email.strip(),),
    ).fetchone()
    if not row:
        return None
    if row["status"] != "Active":
        return None
    if not verify_password(password, row["password_hash"]):
        return None
    token = create_session(conn, row["id"], remember_me=remember_me)
    return {
        "token": token,
        "user": {
            "id": row["id"],
            "name": row["name"],
            "email": row["email"],
            "role": row["role"],
            "department": row["department"],
            "status": row["status"],
        },
    }


def get_session_user(conn: sqlite3.Connection, token: str) -> Optional[dict]:
    if not token:
        return None
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    row = conn.execute(
        """SELECT u.id, u.name, u.email, u.role, u.department, u.status, s.expires_at
           FROM sessions s JOIN users u ON s.user_id = u.id
           WHERE s.token = ?""",
        (token,),
    ).fetchone()
    if not row:
        return None
    if row["expires_at"] < now_iso or row["status"] != "Active":
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
        return None
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "role": row["role"],
        "department": row["department"],
        "status": row["status"],
    }


def logout_session(conn: sqlite3.Connection, token: str) -> None:
    if token:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()


def create_user_record(conn: sqlite3.Connection, name: str, email: str, password: str, role: str, department: str) -> dict:
    if role not in ("Admin", "R&D Engineer", "Viewer"):
        raise ValueError("Invalid role")
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    pwh = hash_password(password)
    cur = conn.execute(
        """INSERT INTO users (name, email, password_hash, role, department, status, created_at)
           VALUES (?, ?, ?, ?, ?, 'Active', ?)""",
        (name.strip(), email.strip().lower(), pwh, role, department.strip() or "R&D", now_iso),
    )
    conn.commit()
    return {
        "id": cur.lastrowid,
        "name": name.strip(),
        "email": email.strip().lower(),
        "role": role,
        "department": department.strip() or "R&D",
        "status": "Active",
        "created_at": now_iso,
    }
