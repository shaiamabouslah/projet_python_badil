from django.conf import settings
from django.db import models
from django.utils import timezone

DEFAULT_TITLE = "Nouvelle discussion"
MAX_TITLE = 80


class Session(models.Model):
    token_hash = models.CharField(max_length=64, primary_key=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="api_sessions")
    expires_at = models.DateTimeField()

    class Meta:
        verbose_name = "session de l'application"


class PasswordReset(models.Model):
    email = models.EmailField(primary_key=True)
    code_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "code de réinitialisation"


class Conversation(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversations")
    title = models.CharField(max_length=MAX_TITLE, default=DEFAULT_TITLE)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = "discussion"

    def __str__(self) -> str:
        return self.title

    def as_dict(self) -> dict:
        return {"id": self.id, "title": self.title, "created_at": self.created_at.isoformat(),
                "updated_at": self.updated_at.isoformat()}


class Message(models.Model):
    ROLES = [("user", "patient"), ("assistant", "Badil")]

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10, choices=ROLES)
    content = models.TextField()
    payload = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["id"]
        verbose_name = "message"

    def __str__(self) -> str:
        return self.content[:60]

    def as_dict(self) -> dict:
        return {"id": self.id, "role": self.role, "content": self.content, "payload": self.payload,
                "created_at": self.created_at.isoformat()}
