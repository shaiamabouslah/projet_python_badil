import hashlib
import secrets
from datetime import timedelta

from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import IsAuthenticated

from badil.web.models import Session

SESSION_DAYS = 30


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def bearer_token(request) -> str | None:
    header = request.META.get("HTTP_AUTHORIZATION", "")
    if not header.startswith("Bearer "):
        return None
    return header.removeprefix("Bearer ").strip() or None


def open_session(user) -> str:
    token = secrets.token_urlsafe(32)
    Session.objects.create(token_hash=digest(token), user=user, expires_at=timezone.now() + timedelta(days=SESSION_DAYS))
    return token


def public_user(user) -> dict:
    return {"id": user.id, "email": user.email, "name": user.first_name}


class BearerAuthentication(BaseAuthentication):
    def authenticate(self, request):
        token = bearer_token(request)
        if token is None:
            return None
        session = Session.objects.select_related("user").filter(
            token_hash=digest(token), expires_at__gt=timezone.now(), user__is_active=True).first()
        if session is None:
            raise AuthenticationFailed("Session expirée, reconnectez-vous.")
        return session.user, token

    def authenticate_header(self, request) -> str:
        return "Bearer"


class SignedIn(IsAuthenticated):
    message = "Connexion requise."
