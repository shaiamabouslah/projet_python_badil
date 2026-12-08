import json

from badil import service
from badil.api import replies
from badil.retrieval.names import resolve
from badil.tribunal.llm import ask

INTENTS = ("substitute", "cheaper", "symptom", "leaflet", "lookup", "range", "compare", "greeting", "thanks", "about",
           "other")
NEEDS_MEDICINE = ("substitute", "cheaper", "leaflet", "lookup", "range", "compare")
SMALL_TALK = ("greeting", "thanks", "about", "other")
ROUTE_SYSTEM = (
    "Tu analyses le message d'un patient tunisien (français, arabe, darija ou mélange) adressé à Badil, un assistant "
    "sur les médicaments. Réponds uniquement par un objet JSON avec les clés : "
    "intent, medicine, medicine2, question, section, max_price.\n"
    "intent : 'substitute' (médicament en rupture, introuvable, à remplacer, équivalent, générique), "
    "'cheaper' (moins cher, prix, économiser), 'symptom' (un symptôme ou un besoin sans nom de médicament), "
    "'leaflet' (question sur un médicament précis : dose, effets indésirables, grossesse, alcool, interactions, "
    "contre-indications), 'lookup' (informations générales sur un médicament : c'est quoi, c koi, à quoi il sert, "
    "son prix, même en écriture SMS), 'range' (les différents types, versions, dosages ou formes d'un même "
    "médicament : « quels Doliprane existent », « différence entre les types de Doliprane »), 'compare' "
    "(différence ou comparaison entre deux médicaments nommés), 'greeting' (bonjour, salut, aslema, salam, ça va), "
    "'thanks' (merci, yaatik saha, chokran, au revoir), 'about' (qui es-tu, présente-toi, ton rôle, ce que tu sais "
    "faire, comment tu marches), 'other' (hors sujet).\n"
    "medicine : le nom du médicament tel qu'écrit par le patient, avec son dosage s'il est donné, sinon null. "
    "Recopie-le même s'il est mal orthographié ou si tu ne le connais pas : tout mot qui ressemble à un nom de "
    "marque ou de molécule est un médicament. "
    "Si le patient ne le nomme pas mais parle du médicament précédent, reprends le médicament précédent fourni.\n"
    "medicine2 : pour 'compare' seulement, le second médicament, sinon null.\n"
    "question : pour 'symptom' et 'leaflet', la question reformulée en français court, sinon null.\n"
    "section : pour 'leaflet' seulement si la demande vise toute une rubrique, une valeur parmi posology, "
    "contraindications, warnings, interactions, pregnancy, side_effects, overdose ; sinon null.\n"
    "max_price : prix maximum en dinars si le patient en donne un, sinon null.\n"
    "Exemples : « zyrtek moins cher » donne intent 'cheaper' et medicine 'zyrtek' ; « c koi le xanaks » donne "
    "intent 'lookup' et medicine 'xanaks' ; « des effets secondaires ? » sans médicament précédent donne intent "
    "'leaflet' et medicine null ; « zyrtek ou aerius, lequel choisir ? » donne intent 'compare', medicine 'zyrtek' "
    "et medicine2 'aerius'."
)
ASK_MEDICINE = (
    "Bien sûr ! De quel médicament parlez-vous ? Donnez-moi son nom, et le dosage si vous l'avez "
    "(par exemple « Doliprane 1000 »)."
)
ASK_SECOND = "Avec quel autre médicament voulez-vous comparer {medicine} ?"
TITLES = {"substitute": "Substitut", "cheaper": "Moins cher", "symptom": "Symptôme", "leaflet": "Notice",
          "lookup": "Fiche", "range": "Gamme", "compare": "Comparaison"}
MAX_TITLE = 60


def text_or_none(value) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def clean_route(raw: dict, previous_medicine: str | None) -> dict:
    intent = raw.get("intent") if raw.get("intent") in INTENTS else "other"
    medicine = text_or_none(raw.get("medicine"))
    section = raw.get("section") if raw.get("section") in service.SECTION_LABELS else None
    price = raw.get("max_price")
    if intent == "substitute" and isinstance(price, (int, float)) and price > 0:
        intent = "cheaper"
    return {
        "intent": intent,
        "medicine": medicine or (previous_medicine if intent in NEEDS_MEDICINE else None),
        "medicine2": text_or_none(raw.get("medicine2")) if intent == "compare" else None,
        "question": raw.get("question") if isinstance(raw.get("question"), str) else None,
        "section": section,
        "max_price": float(price) if isinstance(price, (int, float)) and price > 0 else None,
    }


def fallback_route(text: str) -> dict:
    empty = {"medicine": None, "medicine2": None, "question": None, "section": None, "max_price": None}
    if replies.is_thanks(text):
        return {**empty, "intent": "thanks"}
    if replies.is_greeting(text):
        return {**empty, "intent": "greeting"}
    if resolve(text)["status"] == "confident":
        return {**empty, "intent": "substitute", "medicine": text}
    return {**empty, "intent": "symptom", "question": text}


def route_message(text: str, previous_medicine: str | None = None) -> dict:
    prompt = json.dumps({"message": text, "medicament_precedent": previous_medicine}, ensure_ascii=False)
    try:
        raw = json.loads(ask(ROUTE_SYSTEM, prompt, json_mode=True, temperature=0))
    except Exception:
        return {**fallback_route(text), "fallback": True}
    return clean_route(raw if isinstance(raw, dict) else {}, previous_medicine)


def small_talk(intent: str, text: str) -> str:
    if intent == "greeting":
        return replies.greeting_reply(text)
    if intent == "thanks":
        return replies.thanks_reply()
    if intent == "about":
        return replies.ABOUT
    return replies.OFF_TOPIC


def answer(route: dict, profile: dict | None, text: str = "") -> tuple[str, dict]:
    intent, medicine = route["intent"], route["medicine"]
    if intent in SMALL_TALK:
        return small_talk(intent, text), {}
    if intent in NEEDS_MEDICINE and not medicine:
        return ASK_MEDICINE, {}
    if intent == "substitute":
        result = service.find_substitute(medicine, profile)
        return replies.unresolved_reply(result, medicine) or replies.substitute_reply(result), result
    if intent == "cheaper":
        result = service.cheaper_alternatives(medicine, route["max_price"])
        return replies.unresolved_reply(result, medicine) or replies.cheaper_reply(result, route["max_price"]), result
    if intent == "symptom":
        result = service.medicines_for_symptom(text or route["question"] or "")
        return replies.symptom_reply(result), result
    if intent == "leaflet":
        if route["section"] and not route["question"]:
            result = service.leaflet_section(medicine, route["section"])
        else:
            result = service.ask_leaflet(medicine, text or route["question"] or "")
        return replies.unresolved_reply(result, medicine) or replies.leaflet_reply(result), result
    if intent == "range":
        result = service.medicine_range(medicine)
        return replies.unresolved_reply(result, medicine) or replies.range_reply(result), result
    if intent == "compare":
        if not route.get("medicine2"):
            return ASK_SECOND.format(medicine=medicine), {}
        result = service.compare_medicines(medicine, route["medicine2"])
        return replies.unresolved_reply(result, result.get("query")) or replies.compare_reply(result), result
    result = service.lookup_medicine(medicine)
    return replies.unresolved_reply(result, medicine) or replies.lookup_reply(result), result


def title_for(route: dict, text: str) -> str:
    label = TITLES.get(route["intent"])
    subject = route["medicine"] or route["question"]
    if route["intent"] == "compare" and route.get("medicine2"):
        subject = f"{route['medicine']} / {route['medicine2']}"
    title = f"{label} : {subject}" if label and subject else text
    return title[:MAX_TITLE].strip()


def has_profile(profile: dict | None) -> bool:
    return bool(profile) and any(profile.get(k) for k in ("pregnant", "breastfeeding", "age_years", "allergies"))


def reply(text: str, previous_medicine: str | None, profile: dict | None) -> tuple[str, dict]:
    route = route_message(text, previous_medicine)
    content, result = answer(route, profile if has_profile(profile) else None, text)
    return content, {"type": route["intent"], "route": route, "result": result}
