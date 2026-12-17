import json
import re

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from badil.api import chat, replies
from badil.web import views
from badil.web.models import DEFAULT_TITLE


class Api:
    def __init__(self):
        self.django = Client()

    def call(self, method, path, json_body=None, headers=None, files=None, data=None):
        send = getattr(self.django, method)
        headers = headers or {}
        if files:
            form = dict(data or {})
            form.update({name: SimpleUploadedFile(*file) for name, file in files.items()})
            return send(path, form, headers=headers)
        if json_body is not None:
            return send(path, json.dumps(json_body), content_type="application/json", headers=headers)
        return send(path, headers=headers)

    def get(self, path, headers=None):
        return self.call("get", path, headers=headers)

    def post(self, path, json=None, headers=None, files=None, data=None):
        return self.call("post", path, json, headers, files, data)

    def patch(self, path, json=None, headers=None):
        return self.call("patch", path, json, headers)

    def delete(self, path, headers=None):
        return self.call("delete", path, headers=headers)


@pytest.fixture
def client(db):
    return Api()


def register(client, email="amel@example.com", password="motdepasse1"):
    response = client.post("/auth/register", json={"email": email, "name": "Amel", "password": password})
    assert response.status_code == 200, response.content
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_register_login_and_me(client):
    headers = register(client)
    assert client.get("/me", headers=headers).json()["email"] == "amel@example.com"
    assert client.post("/auth/login", json={"email": "AMEL@example.com ", "password": "motdepasse1"}).status_code == 200
    assert client.post("/auth/login", json={"email": "amel@example.com", "password": "mauvais123"}).status_code == 401
    assert client.post("/auth/register", json={"email": "amel@example.com", "name": "X", "password": "motdepasse1"}).status_code == 409


def test_rejects_weak_password_bad_email_and_missing_token(client):
    assert client.post("/auth/register", json={"email": "a@b.tn", "name": "A", "password": "court"}).status_code == 422
    assert client.post("/auth/register", json={"email": "pas-un-mail", "name": "A", "password": "motdepasse1"}).status_code == 422
    assert client.get("/me").json() == {"detail": "Connexion requise."}
    assert client.get("/me").status_code == 401
    faux = client.get("/me", headers={"Authorization": "Bearer faux"})
    assert faux.status_code == 401 and faux.json() == {"detail": "Session expirée, reconnectez-vous."}


def test_logout_invalidates_token(client):
    headers = register(client)
    assert client.post("/auth/logout", headers=headers).status_code == 200
    assert client.get("/me", headers=headers).status_code == 401


def test_password_reset_with_console_code(client, capsys):
    old_headers = register(client)
    assert client.post("/auth/forgot", json={"email": "inconnu@example.com"}).status_code == 200
    assert client.post("/auth/forgot", json={"email": "amel@example.com"}).status_code == 200
    code = re.search(r"amel@example.com : (\d{6})", capsys.readouterr().out).group(1)
    wrong = "000000" if code != "000000" else "111111"
    assert client.post("/auth/reset", json={"email": "amel@example.com", "code": wrong, "password": "nouveau123"}).status_code == 400
    assert client.post("/auth/reset", json={"email": "amel@example.com", "code": code, "password": "nouveau123"}).status_code == 200
    assert client.get("/me", headers=old_headers).status_code == 401
    assert client.post("/auth/login", json={"email": "amel@example.com", "password": "nouveau123"}).status_code == 200
    assert client.post("/auth/reset", json={"email": "amel@example.com", "code": code, "password": "encore1234"}).status_code == 400


def test_reset_code_locks_after_too_many_attempts(client, capsys):
    register(client)
    client.post("/auth/forgot", json={"email": "amel@example.com"})
    code = re.search(r": (\d{6})", capsys.readouterr().out).group(1)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(views.RESET_ATTEMPTS):
        client.post("/auth/reset", json={"email": "amel@example.com", "code": wrong, "password": "nouveau123"})
    assert client.post("/auth/reset", json={"email": "amel@example.com", "code": code, "password": "nouveau123"}).status_code == 400


def test_conversations_crud_and_isolation(client):
    amel = register(client)
    sami = register(client, email="sami@example.com")
    created = client.post("/conversations", json={}, headers=amel).json()
    assert created["title"] == DEFAULT_TITLE
    renamed = client.patch(f"/conversations/{created['id']}", json={"title": "Tension"}, headers=amel).json()
    assert renamed["title"] == "Tension"
    assert [c["title"] for c in client.get("/conversations", headers=amel).json()] == ["Tension"]
    assert client.get("/conversations", headers=sami).json() == []
    assert client.get(f"/conversations/{created['id']}/messages", headers=sami).status_code == 404
    assert client.delete(f"/conversations/{created['id']}", headers=sami).status_code == 404
    assert client.delete(f"/conversations/{created['id']}", headers=amel).status_code == 200
    assert client.get("/conversations", headers=amel).json() == []


def route(intent, medicine=None, question=None, section=None, max_price=None, medicine2=None):
    return {"intent": intent, "medicine": medicine, "medicine2": medicine2, "question": question, "condition": None, "product": None, "place": None, "schedule": None, "has_prescription": None,
            "tried": None, "for_child": False, "section": section, "max_price": max_price, "language": "fr", "allergies": []}


def test_chat_answers_saves_and_titles(client, monkeypatch):
    seen = []
    monkeypatch.setattr(chat, "route_message", lambda text, previous, history: seen.append((previous, len(history))) or (
        route("substitute", "Aprovel 150") if "rupture" in text else route("leaflet", previous, "alcool ?")))
    monkeypatch.setattr(chat.service, "find_substitute", lambda medicine, profile: {
        "decision": "approve", "tier": "green", "reason": "out_of_stock", "medicine": "APROVEL Comp Pell 150 MG BT 90",
        "substitute": "IRIVEL 150MG Comp Pell Sec BT 90", "requires_validation": None})
    monkeypatch.setattr(chat.service, "ask_leaflet",
                        lambda medicine, question: {"status": "found", "medicine": "APROVEL", "note": None, "passages": []})
    headers = register(client)
    conversation = client.post("/conversations", json={}, headers=headers).json()
    first = client.post(f"/conversations/{conversation['id']}/messages", json={"text": "Aprovel 150 en rupture"},
                        headers=headers).json()
    assert "Irivel 150 mg peut remplacer Aprovel 150 mg" in first["assistant_message"]["content"]
    assert first["assistant_message"]["payload"]["result"]["tier"] == "green"
    assert first["conversation"]["title"] == "Substitut : Aprovel 150"
    client.post(f"/conversations/{conversation['id']}/messages", json={"text": "et avec l'alcool ?"}, headers=headers)
    assert seen == [(None, 0), ("Aprovel 150", 2)]
    history = client.get(f"/conversations/{conversation['id']}/messages", headers=headers).json()
    assert [m["role"] for m in history] == ["user", "assistant", "user", "assistant"]
    assert client.get("/conversations", headers=headers).json()[0]["title"] == "Substitut : Aprovel 150"


def test_chat_failure_saves_nothing(client, monkeypatch):
    monkeypatch.setattr(chat, "route_message", lambda text, previous, history: route("substitute", "Aprovel"))
    monkeypatch.setattr(chat.service, "find_substitute", lambda *a: (_ for _ in ()).throw(RuntimeError("neo4j down")))
    headers = register(client)
    conversation = client.post("/conversations", json={}, headers=headers).json()
    response = client.post(f"/conversations/{conversation['id']}/messages", json={"text": "Aprovel"}, headers=headers)
    assert response.status_code == 503
    assert client.get(f"/conversations/{conversation['id']}/messages", headers=headers).json() == []


def test_answer_handles_missing_medicine_help_and_suggestions(monkeypatch):
    assert chat.answer(route("other"), None)[0] == replies.OFF_TOPIC
    assert chat.answer(route("cheaper"), None)[0] == chat.ASK_MEDICINE
    monkeypatch.setattr(chat.service, "cheaper_alternatives",
                        lambda medicine, price: {"status": "did_you_mean", "suggestions": ["APROVEL 150", "APROZAR 150"]})
    content, result = chat.answer(route("cheaper", "aproval"), None)
    assert "« aproval »" in content and result["suggestions"] == ["APROVEL 150", "APROZAR 150"]
    assert chat.answer(route("thanks"), None, "merci beaucoup")[0] in replies.THANKS_REPLIES
    assert chat.answer(route("about"), None, "qui es-tu ?")[0] == replies.ABOUT
    assert "Badil" in chat.answer(route("greeting"), None, "bonjour")[0]
    assert chat.answer(route("compare", "Doliprane"), None)[0] == chat.ASK_SECOND.format(medicine="Doliprane")


def test_fallback_route_small_talk():
    assert chat.fallback_route("merci beaucoup")["intent"] == "thanks"
    assert chat.fallback_route("bonjour")["intent"] == "greeting"


def test_fallback_route_sends_care_products_to_the_product_search(monkeypatch):
    monkeypatch.setattr(chat, "resolve", lambda text: {"status": "confident"})
    route = chat.fallback_route("quelles sont le gel nettoyant les plus efficace pour une peaux acneique et ou je peux "
                                "les achter avec un budget de 45 d")
    assert (route["intent"], route["product"], route["condition"], route["max_price"]) == (
        "product", "gel nettoyant", "acné", 45.0)
    assert chat.fallback_route("un écran solaire pour peau grasse")["product"] == "écran solaire"
    assert chat.fallback_route("mon augmentin est en rupture")["intent"] == "substitute"
    assert chat.fallback_route("ma fucidine crème est en rupture")["intent"] == "substitute"


def test_clean_route_keeps_second_medicine_only_for_compare():
    raw = {"intent": "compare", "medicine": "zyrtek", "medicine2": " aerius "}
    assert chat.clean_route(raw, None)["medicine2"] == "aerius"
    assert chat.clean_route({**raw, "intent": "lookup"}, None)["medicine2"] is None


def test_clean_route_rejects_bad_llm_output():
    cleaned = chat.clean_route({"intent": "hack", "medicine": " ", "section": "nope", "max_price": -3}, "Amlor 5")
    assert cleaned == route("other")
    follow_up = chat.clean_route({"intent": "leaflet", "medicine": None, "question": "grossesse ?"}, "Amlor 5")
    assert follow_up["medicine"] == "Amlor 5" and follow_up["question"] == "grossesse ?"
    assert chat.clean_route({"intent": "cheaper", "medicine": "Doliprane", "max_price": 5}, None)["max_price"] == 5.0


def test_price_limit_means_cheaper():
    assert chat.clean_route({"intent": "substitute", "medicine": "Augmentin", "max_price": 10}, None)["intent"] == "cheaper"


def test_transcribe_checks_auth_language_and_silence(client, monkeypatch):
    from badil.api import speech
    files = {"audio": ("voice.webm", b"fake-audio", "audio/webm")}
    assert client.post("/transcribe", files=files, data={"language": "fr"}).status_code == 401
    headers = register(client)
    assert client.post("/transcribe", files=files, data={"language": "de"}, headers=headers).status_code == 422
    seen = []
    monkeypatch.setattr(speech, "transcribe", lambda data, name, language: seen.append(language) or "Doliprane en rupture")
    response = client.post("/transcribe", files=files, data={"language": "en"}, headers=headers)
    assert response.json() == {"text": "Doliprane en rupture"} and seen == ["en"]
    monkeypatch.setattr(speech, "transcribe", lambda data, name, language: "")
    assert client.post("/transcribe", files=files, data={"language": "fr"}, headers=headers).status_code == 422


def test_silence_hallucinations_are_dropped():
    from badil.api import speech
    assert speech.SILENCE_RE.search("Sous-titrage ST' 501")
    assert not speech.SILENCE_RE.search("Le Doliprane est en rupture")


def test_recent_turns_carry_the_topic():
    history = [{"role": "user", "content": "j'ai la migraine, pas cher sous 10 dinars", "payload": None},
               {"role": "assistant", "content": "Pour la migraine...", "payload": {"route": {
                   "intent": "symptom", "medicine": None, "condition": "migraine, céphalée", "max_price": 10.0,
                   "question": "x", "section": None}}}]
    turns = chat.recent_turns(history)
    assert turns[0]["role"] == "patient" and "sujet" not in turns[0]
    assert turns[1]["sujet"] == {"intent": "symptom", "condition": "migraine, céphalée", "max_price": 10.0}
    assert chat.previous_medicine(history) is None


def test_location_reaches_the_pharmacy_search(client, monkeypatch):
    monkeypatch.setattr(chat, "route_message", lambda text, previous, history: route("pharmacy"))
    seen = []
    monkeypatch.setattr(chat.service, "nearest_pharmacies",
                        lambda lat, lon, place, kind: seen.append((lat, lon, kind)) or {"status": "need_location", "note": "", "citations": []})
    headers = register(client)
    conversation = client.post("/conversations", json={}, headers=headers).json()
    url = f"/conversations/{conversation['id']}/messages"
    client.post(url, json={"text": "pharmacie proche", "location": {"lat": 36.8, "lon": 10.2}}, headers=headers)
    client.post(url, json={"text": "pharmacie proche"}, headers=headers)
    assert seen == [(36.8, 10.2, "pharmacie"), (None, None, "pharmacie")]
    bad = client.post(url, json={"text": "x", "location": {"lat": 120, "lon": 10}}, headers=headers)
    assert bad.status_code == 422


def test_transcribe_routes_derja_to_vosk(client, monkeypatch):
    from badil.api import speech
    headers = register(client)
    files = {"audio": ("a.webm", b"\x1a\x45\xdf\xa3", "audio/webm")}
    monkeypatch.setattr(speech, "derja_available", lambda: False)
    assert client.post("/transcribe", files=files, data={"language": "ar"}, headers=headers).status_code == 503
    monkeypatch.setattr(speech, "derja_available", lambda: True)
    monkeypatch.setattr(speech, "transcribe_derja", lambda data: "عندي سخانة")
    response = client.post("/transcribe", files=files, data={"language": "ar"}, headers=headers)
    assert response.json() == {"text": "عندي سخانة"}

    def unreadable(data):
        raise speech.AudioError("unreadable audio")
    monkeypatch.setattr(speech, "transcribe_derja", unreadable)
    assert client.post("/transcribe", files=files, data={"language": "ar"}, headers=headers).status_code == 422


def test_unreadable_audio_is_an_audio_error():
    import pytest

    from badil.api import speech
    pytest.importorskip("av")
    with pytest.raises(speech.AudioError):
        speech.to_pcm(b"not audio at all")
