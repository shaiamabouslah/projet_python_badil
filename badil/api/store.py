import hashlib
import hmac
import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from badil.paths import ROOT

DB_FILE = ROOT / "data" / "app" / "badil.db"
HASH_ITERATIONS = 200_000
SESSION_DAYS = 30
RESET_MINUTES = 15
RESET_ATTEMPTS = 5
DEFAULT_TITLE = "Nouvelle discussion"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
    password_hash TEXT NOT NULL, salt TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS resets (
    email TEXT PRIMARY KEY, code_hash TEXT NOT NULL, expires_at TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL, content TEXT NOT NULL, payload TEXT, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages(conversation_id, id);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def later(**delta) -> str:
    return (datetime.now(timezone.utc) + timedelta(**delta)).isoformat()


@contextmanager
def connect():
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_FILE)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def init() -> None:
    with connect() as db:
        db.executescript(SCHEMA)


def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), HASH_ITERATIONS).hex()


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def public_user(row) -> dict:
    return {"id": row["id"], "email": row["email"], "name": row["name"]}


def create_user(email: str, name: str, password: str) -> dict | None:
    salt = secrets.token_hex(16)
    with connect() as db:
        try:
            cursor = db.execute(
                "INSERT INTO users (email, name, password_hash, salt, created_at) VALUES (?, ?, ?, ?, ?)",
                (email, name, hash_password(password, salt), salt, now()))
        except sqlite3.IntegrityError:
            return None
        return {"id": cursor.lastrowid, "email": email, "name": name}


def check_password(email: str, password: str) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if row is None or not hmac.compare_digest(row["password_hash"], hash_password(password, row["salt"])):
        return None
    return public_user(row)


def open_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    with connect() as db:
        db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (digest(token), user_id, later(days=SESSION_DAYS)))
    return token


def session_user(token: str) -> dict | None:
    with connect() as db:
        row = db.execute(
            "SELECT users.* FROM sessions JOIN users ON users.id = sessions.user_id "
            "WHERE token_hash = ? AND expires_at > ?", (digest(token), now())).fetchone()
    return public_user(row) if row else None


def close_session(token: str) -> None:
    with connect() as db:
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (digest(token),))


def start_reset(email: str) -> str | None:
    with connect() as db:
        if db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone() is None:
            return None
        code = f"{secrets.randbelow(10**6):06d}"
        db.execute("INSERT OR REPLACE INTO resets VALUES (?, ?, ?, 0)", (email, digest(code), later(minutes=RESET_MINUTES)))
    return code


def finish_reset(email: str, code: str, password: str) -> bool:
    with connect() as db:
        row = db.execute("SELECT * FROM resets WHERE email = ?", (email,)).fetchone()
        if row is None or row["expires_at"] < now() or row["attempts"] >= RESET_ATTEMPTS:
            return False
        if not hmac.compare_digest(row["code_hash"], digest(code)):
            db.execute("UPDATE resets SET attempts = attempts + 1 WHERE email = ?", (email,))
            return False
        salt = secrets.token_hex(16)
        db.execute("UPDATE users SET password_hash = ?, salt = ? WHERE email = ?", (hash_password(password, salt), salt, email))
        db.execute("DELETE FROM resets WHERE email = ?", (email,))
        db.execute("DELETE FROM sessions WHERE user_id = (SELECT id FROM users WHERE email = ?)", (email,))
    return True


def conversation_row(row) -> dict:
    return {key: row[key] for key in ("id", "title", "created_at", "updated_at")}


def list_conversations(user_id: int) -> list[dict]:
    with connect() as db:
        rows = db.execute("SELECT * FROM conversations WHERE user_id = ? ORDER BY updated_at DESC", (user_id,)).fetchall()
    return [conversation_row(r) for r in rows]


def create_conversation(user_id: int, title: str | None = None) -> dict:
    stamp = now()
    with connect() as db:
        cursor = db.execute("INSERT INTO conversations (user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                            (user_id, title or DEFAULT_TITLE, stamp, stamp))
    return {"id": cursor.lastrowid, "title": title or DEFAULT_TITLE, "created_at": stamp, "updated_at": stamp}


def get_conversation(user_id: int, conversation_id: int) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT * FROM conversations WHERE id = ? AND user_id = ?", (conversation_id, user_id)).fetchone()
    return conversation_row(row) if row else None


def rename_conversation(user_id: int, conversation_id: int, title: str) -> dict | None:
    with connect() as db:
        db.execute("UPDATE conversations SET title = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                   (title, now(), conversation_id, user_id))
    return get_conversation(user_id, conversation_id)


def delete_conversation(user_id: int, conversation_id: int) -> bool:
    with connect() as db:
        cursor = db.execute("DELETE FROM conversations WHERE id = ? AND user_id = ?", (conversation_id, user_id))
    return cursor.rowcount > 0


def add_message(conversation_id: int, role: str, content: str, payload: dict | None = None) -> dict:
    stamp = now()
    with connect() as db:
        cursor = db.execute("INSERT INTO messages (conversation_id, role, content, payload, created_at) VALUES (?, ?, ?, ?, ?)",
                            (conversation_id, role, content, json.dumps(payload, ensure_ascii=False, default=str) if payload else None, stamp))
        db.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (stamp, conversation_id))
    return {"id": cursor.lastrowid, "role": role, "content": content, "payload": payload, "created_at": stamp}


def list_messages(conversation_id: int) -> list[dict]:
    with connect() as db:
        rows = db.execute("SELECT * FROM messages WHERE conversation_id = ? ORDER BY id", (conversation_id,)).fetchall()
    return [{"id": r["id"], "role": r["role"], "content": r["content"],
             "payload": json.loads(r["payload"]) if r["payload"] else None, "created_at": r["created_at"]} for r in rows]
