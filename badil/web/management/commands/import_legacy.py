import json
import sqlite3
from datetime import datetime

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from badil.paths import DATA
from badil.web.models import Conversation, Message

LEGACY_DB = DATA / "app" / "badil.db"


def stamp(value: str) -> datetime:
    return datetime.fromisoformat(value)


class Command(BaseCommand):
    help = "Copie les comptes, discussions et messages de l'ancienne base FastAPI (data/app/badil.db)."

    def handle(self, *args, **options):
        if not LEGACY_DB.exists():
            self.stdout.write("Aucune ancienne base trouvée, rien à importer.")
            return
        db = sqlite3.connect(LEGACY_DB)
        db.row_factory = sqlite3.Row
        User = get_user_model()
        counts = {"comptes": 0, "déjà présents": 0, "discussions": 0, "messages": 0}
        with transaction.atomic():
            for row in db.execute("SELECT * FROM users ORDER BY id"):
                if User.objects.filter(username=row["email"]).exists():
                    counts["déjà présents"] += 1
                    continue
                user = User.objects.create(username=row["email"], email=row["email"], first_name=row["name"],
                                           password=f"badil_pbkdf2${row['salt']}${row['password_hash']}",
                                           date_joined=stamp(row["created_at"]))
                counts["comptes"] += 1
                for old in db.execute("SELECT * FROM conversations WHERE user_id = ? ORDER BY id", (row["id"],)).fetchall():
                    conversation = Conversation.objects.create(user=user, title=old["title"][:80],
                                                               created_at=stamp(old["created_at"]),
                                                               updated_at=stamp(old["updated_at"]))
                    counts["discussions"] += 1
                    messages = db.execute("SELECT * FROM messages WHERE conversation_id = ? ORDER BY id", (old["id"],))
                    Message.objects.bulk_create([
                        Message(conversation=conversation, role=m["role"], content=m["content"],
                                payload=json.loads(m["payload"]) if m["payload"] else None,
                                created_at=stamp(m["created_at"])) for m in messages])
                    counts["messages"] += Message.objects.filter(conversation=conversation).count()
        db.close()
        self.stdout.write(", ".join(f"{k} : {v}" for k, v in counts.items()))
