import json
import secrets
from datetime import timedelta

from django.contrib.auth import authenticate, get_user_model
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from rest_framework.decorators import api_view, authentication_classes, parser_classes, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from badil import pharmacies
from badil.api import chat, speech
from badil.web import serializers, warmup
from badil.web.auth import bearer_token, digest, open_session, public_user
from badil.web.errors import fail
from badil.web.models import DEFAULT_TITLE, Conversation, Message, PasswordReset, Session

RESET_MINUTES = 15
RESET_ATTEMPTS = 5
OK = {"status": "ok"}
User = get_user_model()


def valid(serializer_class, request) -> dict:
    serializer = serializer_class(data=request.data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def signed_in(user) -> Response:
    return Response({"token": open_session(user), "user": public_user(user)})


def owned(request, conversation_id: int) -> Conversation | None:
    return Conversation.objects.filter(id=conversation_id, user=request.user).first()


def json_safe(payload: dict) -> dict:
    return json.loads(json.dumps(payload, ensure_ascii=False, default=str))


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    return Response({"status": "ok", "ready": warmup.READY.is_set(), "derja_speech": speech.derja_available()})


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def register(request):
    data = valid(serializers.Register, request)
    try:
        user = User.objects.create_user(username=data["email"], email=data["email"], password=data["password"],
                                        first_name=data["name"])
    except IntegrityError:
        return fail(409, "Un compte existe déjà avec cette adresse.")
    return signed_in(user)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def login(request):
    data = valid(serializers.Login, request)
    user = authenticate(request, username=data["email"], password=data["password"])
    if user is None:
        return fail(401, "E-mail ou mot de passe incorrect.")
    return signed_in(user)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def logout(request):
    token = bearer_token(request)
    if token is None:
        return fail(401, "Connexion requise.")
    Session.objects.filter(token_hash=digest(token)).delete()
    return Response(OK)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def forgot(request):
    email = valid(serializers.EmailOnly, request)["email"]
    if User.objects.filter(username=email).exists():
        code = f"{secrets.randbelow(10**6):06d}"
        PasswordReset.objects.update_or_create(email=email, defaults={
            "code_hash": digest(code), "expires_at": timezone.now() + timedelta(minutes=RESET_MINUTES), "attempts": 0})
        print(f"[demo] code de réinitialisation pour {email} : {code} (valable {RESET_MINUTES} min)", flush=True)
    return Response({"status": "ok", "message": "Si un compte existe, un code de réinitialisation a été envoyé."})


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def reset(request):
    data = valid(serializers.Reset, request)
    with transaction.atomic():
        pending = PasswordReset.objects.select_for_update().filter(email=data["email"]).first()
        if pending is None or pending.expires_at < timezone.now() or pending.attempts >= RESET_ATTEMPTS:
            return fail(400, "Code invalide ou expiré.")
        if not constant_time_compare(pending.code_hash, digest(data["code"].strip())):
            PasswordReset.objects.filter(email=data["email"]).update(attempts=F("attempts") + 1)
            return fail(400, "Code invalide ou expiré.")
        user = User.objects.get(username=data["email"])
        user.set_password(data["password"])
        user.save(update_fields=["password"])
        pending.delete()
        Session.objects.filter(user=user).delete()
    return Response(OK)


@api_view(["GET"])
def me(request):
    return Response(public_user(request.user))


@api_view(["GET", "POST"])
def conversations(request):
    if request.method == "GET":
        return Response([c.as_dict() for c in request.user.conversations.all()])
    title = (valid(serializers.NewConversation, request).get("title") or "").strip()
    return Response(Conversation.objects.create(user=request.user, title=title or DEFAULT_TITLE).as_dict())


@api_view(["PATCH", "DELETE"])
def conversation(request, conversation_id: int):
    found = owned(request, conversation_id)
    if found is None:
        return fail(404, "Discussion introuvable.")
    if request.method == "DELETE":
        found.delete()
        return Response(OK)
    found.title = valid(serializers.Title, request)["title"].strip()
    found.updated_at = timezone.now()
    found.save(update_fields=["title", "updated_at"])
    return Response(found.as_dict())


@api_view(["GET", "POST"])
def messages(request, conversation_id: int):
    found = owned(request, conversation_id)
    if found is None:
        return fail(404, "Discussion introuvable.")
    history = [m.as_dict() for m in found.messages.all()]
    if request.method == "GET":
        return Response(history)
    data = valid(serializers.NewMessage, request)
    text = data["text"].strip()
    profile = dict(data["profile"]) if data["profile"] else None
    try:
        content, payload = chat.reply(text, history, profile, dict(data["location"]) if data["location"] else None)
    except Exception as error:
        print(f"chat error: {error!r}", flush=True)
        return fail(503, "Service momentanément indisponible, réessayez dans un instant.")
    with transaction.atomic():
        asked = Message.objects.create(conversation=found, role="user", content=text)
        answered = Message.objects.create(conversation=found, role="assistant", content=content, payload=json_safe(payload))
        if not history and found.title == DEFAULT_TITLE:
            found.title = chat.title_for(payload["route"], text)
        found.updated_at = answered.created_at
        found.save(update_fields=["title", "updated_at"])
    return Response({"user_message": asked.as_dict(), "assistant_message": answered.as_dict(),
                     "conversation": found.as_dict()})


@api_view(["GET"])
def nearby_places(request):
    query = serializers.NearbyPlaces(data=request.query_params)
    query.is_valid(raise_exception=True)
    if not pharmacies.places():
        return fail(503, "La liste des pharmacies n'est pas encore disponible.")
    q = query.validated_data
    return Response(pharmacies.nearest(q["lat"], q["lon"], q["kind"] or None, q["limit"], q["radius_km"]))


@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser])
def transcribe(request):
    language = request.data.get("language", "fr")
    if language not in speech.LANGUAGES:
        return fail(422, "Langue non prise en charge (fr, en ou ar).")
    if language == speech.DERJA and not speech.derja_available():
        return fail(503, "La dictée en darija n'est pas installée sur ce serveur.")
    audio = request.FILES.get("audio")
    if audio is None:
        return fail(422, "Aucun son reçu.")
    data = audio.read(speech.MAX_BYTES + 1)
    if len(data) > speech.MAX_BYTES:
        return fail(413, "Enregistrement trop long, gardez-le sous une minute.")
    if not data:
        return fail(422, "Aucun son reçu.")
    try:
        text = speech.transcribe(data, audio.name or "audio.webm", language)
    except speech.AudioError:
        return fail(422, "Enregistrement illisible ou trop long, réessayez.")
    except Exception as error:
        print(f"transcribe error: {error!r}", flush=True)
        return fail(503, "La transcription est indisponible, réessayez.")
    if not text:
        return fail(422, "Je n'ai rien entendu. Parlez un peu plus près du micro.")
    return Response({"text": text})
