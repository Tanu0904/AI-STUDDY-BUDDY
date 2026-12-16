import os
import re
import hmac
import hashlib
import sqlite3
from pathlib import Path

AUTH_DB = Path(__file__).with_name("accounts.sqlite3")
STUDY_DB = Path(__file__).with_name("study_buddy.sqlite3")
ITERATIONS = 310_000

def _connect():
    conn = sqlite3.connect(AUTH_DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_auth():
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                display_name TEXT NOT NULL,
                salt BLOB NOT NULL,
                password_hash BLOB NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS quiz_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                subject TEXT NOT NULL,
                quiz_title TEXT NOT NULL,
                score INTEGER NOT NULL,
                total INTEGER NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

def _hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)

def _migrate_legacy_documents(username):
    """Assign pre-login local documents to the first account created."""
    if not STUDY_DB.exists():
        return
    conn = sqlite3.connect(STUDY_DB)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"docs", "chunks"}.issubset(tables):
            return
        rows = conn.execute("SELECT DISTINCT subject FROM docs").fetchall()
        for (subject,) in rows:
            if "::" not in subject:
                scoped = f"{username}::{subject}"
                conn.execute("UPDATE docs SET subject=? WHERE subject=?", (scoped, subject))
                conn.execute("UPDATE chunks SET subject=? WHERE subject=?", (scoped, subject))
        conn.commit()
    finally:
        conn.close()

def register_user(username, display_name, password):
    init_auth()
    username = username.strip().lower()
    display_name = display_name.strip() or username
    if not re.fullmatch(r"[a-z0-9_.-]{3,24}", username):
        return False, "Username must be 3–24 characters: letters, numbers, dot, underscore or hyphen."
    if len(password) < 8:
        return False, "Use a password with at least 8 characters."
    with _connect() as conn:
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        salt = os.urandom(16)
        try:
            conn.execute(
                "INSERT INTO users(username,display_name,salt,password_hash) VALUES(?,?,?,?)",
                (username, display_name, salt, _hash_password(password, salt))
            )
        except sqlite3.IntegrityError:
            return False, "That username is already registered. Choose another or sign in."
    if count == 0:
        _migrate_legacy_documents(username)
    return True, {"username": username, "display_name": display_name}

def authenticate_user(username, password):
    init_auth()
    username = username.strip().lower()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    if not row:
        return False, "Incorrect username or password."
    candidate = _hash_password(password, row["salt"])
    if not hmac.compare_digest(candidate, row["password_hash"]):
        return False, "Incorrect username or password."
    return True, {"username": row["username"], "display_name": row["display_name"]}

def get_user_subjects(username):
    if not STUDY_DB.exists():
        return []
    conn = sqlite3.connect(STUDY_DB)
    try:
        prefix = username + "::"
        rows = conn.execute(
            "SELECT DISTINCT subject FROM docs WHERE substr(subject,1,?)=? ORDER BY subject",
            (len(prefix), prefix)
        ).fetchall()
        return [r[0].split("::", 1)[1] for r in rows]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()

def subject_key(username, subject):
    return f"{username}::{subject}"

def save_attempt(username, subject, title, score, total):
    init_auth()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO quiz_attempts(username,subject,quiz_title,score,total) VALUES(?,?,?,?,?)",
            (username, subject, title, int(score), int(total))
        )

def get_attempts(username, limit=100):
    init_auth()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT subject,quiz_title,score,total,created_at FROM quiz_attempts "
            "WHERE username=? ORDER BY id DESC LIMIT ?",
            (username, limit)
        ).fetchall()
        return [dict(r) for r in rows]

def update_password(username, current_password, new_password):
    if len(new_password) < 8:
        return False, "New password must contain at least 8 characters."
    with _connect() as conn:
        row = conn.execute("SELECT salt,password_hash FROM users WHERE username=?", (username,)).fetchone()
        if not row or not hmac.compare_digest(_hash_password(current_password, row["salt"]), row["password_hash"]):
            return False, "Current password is incorrect."
        salt = os.urandom(16)
        conn.execute("UPDATE users SET salt=?,password_hash=? WHERE username=?",
                     (salt, _hash_password(new_password, salt), username))
    return True, "Password updated."
