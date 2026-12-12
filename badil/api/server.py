import os
import re
import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from badil.api import chat, speech, store

MIN_PASSWORD = 8
MAX_TITLE = 80
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
WARM_UP = os.environ.get("BADIL_WARM_UP", "1") == "1"
MAX_MESSAGE = 1000
READY = threading.Event()


@asynccontextmanager
async def lifespan(_: FastAPI):
    store.init()
    if WARM_UP:
        from badil import service
        def warm() -> None:
            try:
                service.warm_up()
            except Exception as error:
                print(f"warm-up error: {error!r}", flush=True)
            finally:
                READY.set()

        threading.Thread(target=warm, daemon=True).start()
    else:
        READY.set()
    yield


app = FastAPI(title="Badil API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class Register(BaseModel):
    email: str
    name: str = Field(min_length=1, max_length=60)
    password: str


class Login(BaseModel):
    email: str
    password: str


class Forgot(BaseModel):
    email: str


class Reset(BaseModel):
    email: str
    code: str
    password: str


class Title(BaseModel):
    title: str = Field(min_length=1, max_length=MAX_TITLE)


class Profile(BaseModel):
    pregnant: bool = False
    breastfeeding: bool = False
    age_years: int | None = Field(default=None, ge=0, le=120)
    allergies: list[str] = []


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_MESSAGE)
    profile: Profile | None = None


class NewConversation(BaseModel):
    title: str | None = Field(default=None, max_length=MAX_TITLE)


def clean_email(email: str) -> str:
    email = email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "Adresse e-mail invalide.")
    return email


def check_strength(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise HTTPException(422, f"Le mot de passe doit contenir au moins {MIN_PASSWORD} caractères.")


def bearer(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Connexion requise.")
    return authorization.removeprefix("Bearer ").strip()


def current_user(token: str = Depends(bearer)) -> dict:
    user = store.session_user(token)
    if user is None:
        raise HTTPException(401, "Session expirée, reconnectez-vous.")
    return user


def owned(conversation_id: int, user: dict) -> dict:
    conversation = store.get_conversation(user["id"], conversation_id)
    if conversation is None:
        raise HTTPException(404, "Discussion introuvable.")
    return conversation


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "ready": READY.is_set()}


@app.post("/auth/register")
def register(body: Register) -> dict:
    email = clean_email(body.email)
    check_strength(body.password)
    user = store.create_user(email, body.name.strip(), body.password)
    if user is None:
        raise HTTPException(409, "Un compte existe déjà avec cette adresse.")
    return {"token": store.open_session(user["id"]), "user": user}


@app.post("/auth/login")
def login(body: Login) -> dict:
    user = store.check_password(clean_email(body.email), body.password)
    if user is None:
        raise HTTPException(401, "E-mail ou mot de passe incorrect.")
    return {"token": store.open_session(user["id"]), "user": user}


@app.post("/auth/logout")
def logout(token: str = Depends(bearer)) -> dict:
    store.close_session(token)
    return {"status": "ok"}


@app.post("/auth/forgot")
def forgot(body: Forgot) -> dict:
    email = clean_email(body.email)
    code = store.start_reset(email)
    if code:
        print(f"[demo] code de réinitialisation pour {email} : {code} (valable {store.RESET_MINUTES} min)", flush=True)
    return {"status": "ok", "message": "Si un compte existe, un code de réinitialisation a été envoyé."}


@app.post("/auth/reset")
def reset(body: Reset) -> dict:
    email = clean_email(body.email)
    check_strength(body.password)
    if not store.finish_reset(email, body.code.strip(), body.password):
        raise HTTPException(400, "Code invalide ou expiré.")
    return {"status": "ok"}


@app.get("/me")
def me(user: dict = Depends(current_user)) -> dict:
    return user


@app.get("/conversations")
def conversations(user: dict = Depends(current_user)) -> list[dict]:
    return store.list_conversations(user["id"])


@app.post("/conversations")
def new_conversation(body: NewConversation, user: dict = Depends(current_user)) -> dict:
    return store.create_conversation(user["id"], body.title.strip() if body.title else None)


@app.patch("/conversations/{conversation_id}")
def rename(conversation_id: int, body: Title, user: dict = Depends(current_user)) -> dict:
    owned(conversation_id, user)
    return store.rename_conversation(user["id"], conversation_id, body.title.strip())


@app.delete("/conversations/{conversation_id}")
def delete(conversation_id: int, user: dict = Depends(current_user)) -> dict:
    owned(conversation_id, user)
    store.delete_conversation(user["id"], conversation_id)
    return {"status": "ok"}


@app.get("/conversations/{conversation_id}/messages")
def messages(conversation_id: int, user: dict = Depends(current_user)) -> list[dict]:
    owned(conversation_id, user)
    return store.list_messages(conversation_id)


@app.post("/conversations/{conversation_id}/messages")
def send(conversation_id: int, body: Message, user: dict = Depends(current_user)) -> dict:
    conversation = owned(conversation_id, user)
    history = store.list_messages(conversation_id)
    text = body.text.strip()
    try:
        content, payload = chat.reply(text, history, body.profile.model_dump() if body.profile else None)
    except Exception as error:
        print(f"chat error: {error!r}", flush=True)
        raise HTTPException(503, "Service momentanément indisponible, réessayez dans un instant.") from error
    user_message = store.add_message(conversation_id, "user", text)
    assistant_message = store.add_message(conversation_id, "assistant", content, payload)
    if not history and conversation["title"] == store.DEFAULT_TITLE:
        store.rename_conversation(user["id"], conversation_id, chat.title_for(payload["route"], text))
    return {"user_message": user_message, "assistant_message": assistant_message,
            "conversation": store.get_conversation(user["id"], conversation_id)}


@app.post("/transcribe")
def transcribe(audio: UploadFile = File(...), language: str = Form("fr"), user: dict = Depends(current_user)) -> dict:
    if language not in speech.PROMPTS:
        raise HTTPException(422, "Langue non prise en charge (fr ou en).")
    data = audio.file.read(speech.MAX_BYTES + 1)
    if len(data) > speech.MAX_BYTES:
        raise HTTPException(413, "Enregistrement trop long, gardez-le sous une minute.")
    if not data:
        raise HTTPException(422, "Aucun son reçu.")
    try:
        text = speech.transcribe(data, audio.filename or "audio.webm", language)
    except Exception as error:
        print(f"transcribe error: {error!r}", flush=True)
        raise HTTPException(503, "La transcription est indisponible, réessayez.") from error
    if not text:
        raise HTTPException(422, "Je n'ai rien entendu. Parlez un peu plus près du micro.")
    return {"text": text}
