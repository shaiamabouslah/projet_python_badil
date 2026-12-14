import hashlib
import json
import sqlite3

from django.contrib.auth import get_user_model
from django.core.management import call_command

from badil.web.management.commands import import_legacy
from badil.web.models import Conversation

SALT = "00112233445566778899aabbccddeeff"
STAMP = "2026-12-10T10:00:00+00:00"


def legacy_db(path):
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT, name TEXT, password_hash TEXT, salt TEXT, created_at TEXT);
        CREATE TABLE conversations (id INTEGER PRIMARY KEY, user_id INTEGER, title TEXT, created_at TEXT, updated_at TEXT);
        CREATE TABLE messages (id INTEGER PRIMARY KEY, conversation_id INTEGER, role TEXT, content TEXT, payload TEXT,
                               created_at TEXT);""")
    digest = hashlib.pbkdf2_hmac("sha256", b"motdepasse1", bytes.fromhex(SALT), 200_000).hex()
    db.execute("INSERT INTO users VALUES (1, 'amel@example.com', 'Amel', ?, ?, ?)", (digest, SALT, STAMP))
    db.execute("INSERT INTO conversations VALUES (1, 1, 'Substitut : Aprovel', ?, ?)", (STAMP, STAMP))
    db.execute("INSERT INTO messages VALUES (1, 1, 'user', 'Aprovel en rupture', NULL, ?)", (STAMP,))
    db.execute("INSERT INTO messages VALUES (2, 1, 'assistant', 'Irivel peut le remplacer.', ?, ?)",
               (json.dumps({"type": "substitute"}), STAMP))
    db.commit()
    db.close()


def test_import_keeps_accounts_history_and_old_password(db, tmp_path, monkeypatch, client):
    legacy_db(tmp_path / "badil.db")
    monkeypatch.setattr(import_legacy, "LEGACY_DB", tmp_path / "badil.db")
    call_command("import_legacy")
    call_command("import_legacy")
    user = get_user_model().objects.get(username="amel@example.com")
    conversation = Conversation.objects.get(user=user)
    assert conversation.title == "Substitut : Aprovel"
    assert [m.role for m in conversation.messages.all()] == ["user", "assistant"]
    assert client.post("/auth/login", data={"email": "amel@example.com", "password": "mauvais123"},
                       content_type="application/json").status_code == 401
    assert client.post("/auth/login", data={"email": "amel@example.com", "password": "motdepasse1"},
                       content_type="application/json").status_code == 200
    user.refresh_from_db()
    assert user.password.startswith("pbkdf2_sha256$")


def test_health_and_admin_pages(client, admin_client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/admin/").status_code == 302
    assert admin_client.get("/admin/").status_code == 200
    assert admin_client.get("/admin/web/conversation/").status_code == 200
    assert admin_client.get("/admin/web/message/").status_code == 200
