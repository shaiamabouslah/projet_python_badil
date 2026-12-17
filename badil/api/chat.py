import json
import re

from badil import locations, schedule, service
from badil.api import allergy_check, crisis, prescription_check, replies, writer
from badil.llm import ask
from badil.retrieval.names import resolve
from badil.text import normalize

INTENTS = ("substitute", "cheaper", "symptom", "product", "pharmacy", "schedule", "leaflet", "lookup", "range", "compare", "greeting", "thanks", "about",
           "other")
NEEDS_MEDICINE = ("substitute", "cheaper", "leaflet", "lookup", "range", "compare")
SMALL_TALK = ("greeting", "thanks", "about", "other")
EXACT_REPLIES = ("pharmacy", "schedule")
ROUTE_SYSTEM = (
    "Tu analyses le message d'un patient tunisien (français, arabe, darija ou mélange) adressé à Badil, un assistant "
    "sur les médicaments. Réponds uniquement par un objet JSON avec les clés : "
    "intent, medicine, medicine2, question, condition, product, place, schedule, tried, for_child, section, "
    "max_price, language, allergies, has_prescription.\n"
    "Tu reçois aussi les derniers échanges (historique). Un message court ou une suite (« et pour un enfant ? », "
    "« je ne sais pas », « il n'a pas marché », « moins cher ? ») continue le même sujet que l'échange précédent : "
    "garde le même intent, le même symptôme, le même médicament et le même budget, sauf si le patient change "
    "clairement de sujet.\n"
    "intent : 'substitute' (médicament en rupture, introuvable, à remplacer, équivalent, générique), "
    "'cheaper' (un médicament nommé, moins cher), 'symptom' (un symptôme ou un besoin sans nom de médicament à "
    "remplacer, même si le patient veut quelque chose de pas cher), 'product' (un produit de soin ou de "
    "parapharmacie d'un type précis : gel nettoyant, crème hydratante, écran solaire, shampooing, sérum, déodorant, "
    "dentifrice, lait bébé…, y compris où l'acheter et à quel prix), 'pharmacy' (trouver une pharmacie proche, "
    "ouverte ou dans une ville ou un quartier), 'schedule' (noter un traitement dans le calendrier, un rappel de "
    "prise : « rappelle-moi de prendre… », « je prends X 3 fois par jour pendant 7 jours », « 10 jours par mois »), "
    "'leaflet' (question sur un médicament précis : dose, effets indésirables, grossesse, alcool, interactions, "
    "contre-indications), 'lookup' (informations générales sur un médicament : c'est quoi, c koi, à quoi il sert, "
    "son prix, même en écriture SMS), 'range' (les différents types, versions, dosages ou formes d'un même "
    "médicament : « quels Doliprane existent », « différence entre les types de Doliprane »), 'compare' "
    "(différence ou comparaison entre deux médicaments nommés), 'greeting' (bonjour, salut, aslema, salam, ça va), "
    "'thanks' (merci, yaatik saha, y3aychek, chokran, au revoir ; « yaatik saha » est un remerciement, pas une "
    "salutation),'about' (qui es-tu, présente-toi, ton rôle, ce que tu sais "
    "faire, comment tu marches ; si le message salue ET demande qui tu es, c'est 'about'), 'other' (hors sujet).\n"
    "medicine : le nom du médicament tel qu'écrit par le patient, avec son dosage s'il est donné, sinon null. "
    "Recopie-le même s'il est mal orthographié ou si tu ne le connais pas : tout mot qui ressemble à un nom de "
    "marque ou de molécule est un médicament. "
    "Si le patient ne le nomme pas mais parle du médicament précédent, reprends le médicament précédent fourni.\n"
    "medicine2 : pour 'compare' seulement, le second médicament, sinon null.\n"
    "question : pour 'symptom' et 'leaflet', la demande complète reformulée en une phrase française autonome, en "
    "tenant compte de l'historique, sinon null.\n"
    "product : pour 'product', le type de produit en 1 à 3 mots français, sans le problème de peau "
    "(par exemple « gel nettoyant », « écran solaire », « shampooing »), sinon null.\n"
    "condition : pour 'product', le problème ou le type de peau ou de cheveux en 1 à 4 termes séparés par des "
    "virgules (par exemple « acné, peau grasse, imperfections »), sinon null. Pour 'symptom', le problème de santé en 2 à 5 termes médicaux français séparés par des virgules, "
    "tels qu'on les lit dans une notice (par exemple « angine, pharyngite, mal de gorge » ou « migraine, céphalée, "
    "maux de tête » ou « insomnie, troubles du sommeil »), sinon null.\n"
    "place : pour 'pharmacy', la ville ou le quartier nommé par le patient (par exemple « La Marsa »), sinon null.\n"
    "schedule : pour 'schedule', un objet {medicine, times_per_day, every_hours, times, duration_days, "
    "days_per_month, start} rempli uniquement avec ce que dit le patient (times : heures « HH:MM » s'il les donne, "
    "start : date AAAA-MM-JJ s'il la donne, « demain » compris), les autres valeurs à null ; ne devine jamais une "
    "posologie. Sinon null.\n"
    "tried : pour 'symptom', le médicament que le patient a déjà pris sans effet, sinon null.\n"
    "for_child : true si la demande concerne un enfant ou un bébé (y compris dans l'historique), sinon false.\n"
    "section : pour 'leaflet' seulement si la demande vise toute une rubrique, une valeur parmi posology, "
    "contraindications, warnings, interactions, pregnancy, side_effects, overdose ; sinon null.\n"
    "max_price : prix maximum en dinars si le patient donne un budget (« pas cher, 10 dinars max », « sous 10 DT », "
    "même s'il écrit maladroitement « au dessus de 10 d » en voulant dire pas plus de 10), sinon null.\n"
    "language : la langue du dernier message du patient : 'fr' (français), 'ar' (arabe ou dialecte tunisien écrit en "
    "lettres arabes), 'darija' (dialecte tunisien écrit en lettres latines, souvent avec des chiffres : « 3andi », "
    "« chnowa », « famma », « nechri »), 'en' (anglais). Un message mélangé darija et français est 'darija'.\n"
    "allergies : la liste des substances, familles ou médicaments auxquels le patient dit être allergique (par "
    "exemple [« pénicilline »]), sinon []. Si le dernier tour de Badil contient « question_allergie » et que le "
    "patient répond oui (oui, ih, aywa, نعم, yes), mets ces familles dans allergies et garde l'intent et le "
    "médicament de l'échange précédent ; s'il répond non, mets [] et garde aussi l'intent et le médicament.\n"
    "has_prescription : pour 'symptom', true si le patient dit avoir une ordonnance, false s'il dit ne pas en avoir ; "
    "si le dernier tour de Badil contient « question_ordonnance », une réponse oui (oui, ih, aywa, نعم, yes) donne true et non (non, la, lé, لا, no) donne false, en "
    "gardant l'intent, la condition et le budget de l'échange précédent ; sinon null.\n"
    "Exemples : « zyrtek moins cher » donne intent 'cheaper' et medicine 'zyrtek' ; « c koi le xanaks » donne "
    "intent 'lookup' et medicine 'xanaks' ; « des effets secondaires ? » sans médicament précédent donne intent "
    "'leaflet' et medicine null ; « zyrtek ou aerius, lequel choisir ? » donne intent 'compare', medicine 'zyrtek' "
    "et medicine2 'aerius' ; « j'ai la migraine, un médicament pas cher sous 10 dinars » donne intent 'symptom', "
    "condition 'migraine, céphalée, maux de tête' et max_price 10 ; « un gel nettoyant pour peau acnéique, budget "
    "45 dinars » donne intent 'product', product 'gel nettoyant', condition 'acné, peau grasse, imperfections' et "
    "max_price 45."
)
ASK_MEDICINE = (
    "Bien sûr ! De quel médicament parlez-vous ? Donnez-moi son nom, et le dosage si vous l'avez "
    "(par exemple « Doliprane 1000 »)."
)
ASK_PRODUCT = "Quel type de produit cherchez-vous ? Par exemple un gel nettoyant, une crème hydratante ou un écran solaire."
ASK_SECOND = "Avec quel autre médicament voulez-vous comparer {medicine} ?"
TITLES = {"substitute": "Substitut", "cheaper": "Moins cher", "symptom": "Symptôme", "product": "Produit",
          "pharmacy": "Pharmacie", "schedule": "Rappel", "leaflet": "Notice",
          "lookup": "Fiche", "range": "Gamme", "compare": "Comparaison"}
PRODUCT_TYPES = {"gel nettoyant": "gel nettoyant", "ecran solaire": "écran solaire", "creme solaire": "crème solaire",
                 "creme hydratante": "crème hydratante", "eau micellaire": "eau micellaire",
                 "lait demaquillant": "lait démaquillant", "baume a levres": "baume à lèvres", "shampooing": "shampooing",
                 "deodorant": "déodorant", "dentifrice": "dentifrice", "lait bebe": "lait bébé", "nettoyant": "nettoyant",
                 "serum": "sérum", "lotion": "lotion", "gommage": "gommage", "masque": "masque", "savon": "savon",
                 "creme": "crème"}
GENERIC_PRODUCTS = {"crème", "lotion", "nettoyant", "sérum", "masque", "savon"}
SKIN_CONDITIONS = {"acne": "acné", "imperfection": "imperfections", "peau grasse": "peau grasse",
                   "peau seche": "peau sèche", "peau sensible": "peau sensible", "pellicule": "pellicules",
                   "cheveux gras": "cheveux gras", "eczema": "eczéma"}
BUDGET_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:d|dt|tnd|dinars?)\b")
MAX_TITLE = 60
HISTORY_TURNS = 6
HISTORY_CHARS = 240
ROUTE_MEMORY = ("intent", "medicine", "medicine2", "condition", "product", "place", "schedule", "has_prescription",
                "tried", "for_child", "max_price", "allergies")
LANGUAGES = ("fr", "ar", "darija", "en")
ARABIC_RE = re.compile(r"[\u0600-\u06ff]")


def language_of(text: str) -> str:
    return "ar" if ARABIC_RE.search(text or "") else "fr"


def text_or_none(value) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def clean_route(raw: dict, previous_medicine: str | None, text: str = "") -> dict:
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
        "question": text_or_none(raw.get("question")),
        "condition": text_or_none(raw.get("condition")) if intent in ("symptom", "product") else None,
        "product": text_or_none(raw.get("product")) if intent == "product" else None,
        "place": text_or_none(raw.get("place")) if intent == "pharmacy" else None,
        "schedule": raw["schedule"] if intent == "schedule" and isinstance(raw.get("schedule"), dict) else None,
        "has_prescription": raw["has_prescription"] if intent == "symptom" and isinstance(raw.get("has_prescription"), bool)
        else None,
        "tried": text_or_none(raw.get("tried")) if intent == "symptom" else None,
        "for_child": raw.get("for_child") is True,
        "section": section,
        "max_price": float(price) if isinstance(price, (int, float)) and price > 0 else None,
        "language": raw.get("language") if raw.get("language") in LANGUAGES else language_of(text),
        "allergies": [a.strip() for a in raw.get("allergies") or [] if isinstance(a, str) and a.strip()],
    }


def fallback_route(text: str) -> dict:
    empty = {"medicine": None, "medicine2": None, "question": None, "condition": None, "product": None, "place": None,
             "schedule": None, "has_prescription": None, "tried": None,
             "for_child": False, "section": None, "max_price": None, "language": language_of(text), "allergies": []}
    if replies.is_thanks(text):
        return {**empty, "intent": "thanks"}
    if replies.is_greeting(text):
        return {**empty, "intent": "greeting"}
    plain = normalize(text)
    product = next((label for word, label in PRODUCT_TYPES.items() if re.search(rf"\b{word}s?\b", plain)), None)
    named = resolve(text)["status"] == "confident"
    if product and not (named and product in GENERIC_PRODUCTS):
        conditions = [label for word, label in SKIN_CONDITIONS.items() if word in plain]
        budget = BUDGET_RE.search(plain)
        return {**empty, "intent": "product", "product": product, "condition": ", ".join(dict.fromkeys(conditions)) or None,
                "max_price": float(budget.group(1).replace(",", ".")) if budget else None}
    if named:
        return {**empty, "intent": "substitute", "medicine": text}
    return {**empty, "intent": "symptom", "question": text}


def llm_route(text: str, previous_medicine: str | None = None, history: list[dict] | None = None) -> dict:
    prompt = json.dumps({"historique": history or [], "medicament_precedent": previous_medicine,
                         "date_du_jour": schedule.today().isoformat(), "message": text}, ensure_ascii=False)
    raw = json.loads(ask(ROUTE_SYSTEM, prompt, json_mode=True, temperature=0))
    return clean_route(raw if isinstance(raw, dict) else {}, previous_medicine, text)


def route_message(text: str, previous_medicine: str | None = None, history: list[dict] | None = None) -> dict:
    try:
        return llm_route(text, previous_medicine, history)
    except Exception:
        return {**fallback_route(text), "fallback": True}


def small_talk(intent: str, text: str) -> str:
    if intent == "greeting":
        return replies.greeting_reply(text)
    if intent == "thanks":
        return replies.thanks_reply()
    if intent == "about":
        return replies.about_reply(text)
    return replies.OFF_TOPIC


def answer(route: dict, profile: dict | None, text: str = "", location: dict | None = None) -> tuple[str, dict]:
    intent, medicine = route["intent"], route["medicine"]
    if intent in SMALL_TALK:
        return small_talk(intent, text), {}
    if intent == "pharmacy":
        where = location or {}
        place = route.get("place") or (text if locations.find_place(text) else None)
        result = service.nearest_pharmacies(where.get("lat"), where.get("lon"), place, locations.kind_asked(text))
        return replies.pharmacy_reply(result), result
    if intent == "schedule":
        details = route.get("schedule") or {}
        result = service.treatment_plan(details.get("medicine") or medicine, **{
            key: details.get(key) for key in service.PLAN_FIELDS})
        return replies.schedule_reply(result), result
    if intent in NEEDS_MEDICINE and not medicine:
        return ASK_MEDICINE, {}
    if intent == "substitute":
        result = service.find_substitute(medicine, profile)
        return replies.unresolved_reply(result, medicine) or replies.substitute_reply(result), result
    if intent == "cheaper":
        result = service.cheaper_alternatives(medicine, route["max_price"])
        return replies.unresolved_reply(result, medicine) or replies.cheaper_reply(result, route["max_price"]), result
    if intent == "symptom":
        result = service.medicines_for_symptom(route["question"] or text, search_text=route.get("condition"),
                                               max_price=route["max_price"], tried=route.get("tried"),
                                               for_child=route.get("for_child", False))
        return replies.symptom_reply(result, mention_tried=route.get("tried_is_new", True)), result
    if intent == "product":
        if not route.get("product"):
            return ASK_PRODUCT, {}
        result = service.find_products(route["product"], route.get("condition"), route["max_price"])
        return replies.product_reply(result), result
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
    subject = route["medicine"] or (route.get("schedule") or {}).get("medicine") or route.get("product") or \
        route.get("place") or (route.get("condition") or "").split(",")[0].strip() or route["question"]
    if route["intent"] == "compare" and route.get("medicine2"):
        subject = f"{route['medicine']} / {route['medicine2']}"
    title = f"{label} : {subject}" if label and subject else text
    return title[:MAX_TITLE].strip()


def has_profile(profile: dict | None) -> bool:
    return bool(profile) and any(profile.get(k) for k in ("pregnant", "breastfeeding", "age_years", "allergies"))


def previous_medicine(history: list[dict]) -> str | None:
    for message in reversed(history):
        route = (message.get("payload") or {}).get("route") or {}
        if message["role"] == "assistant" and route.get("medicine"):
            return route["medicine"]
    return None


def previous_value(history: list[dict], key: str):
    for message in reversed(history):
        route = (message.get("payload") or {}).get("route")
        if message["role"] == "assistant" and route:
            return route.get(key)
    return None


def recent_turns(history: list[dict]) -> list[dict]:
    turns = []
    for message in history[-HISTORY_TURNS:]:
        turn = {"role": "patient" if message["role"] == "user" else "badil", "texte": message["content"][:HISTORY_CHARS]}
        payload = message.get("payload") or {}
        route = payload.get("route")
        if route:
            turn["sujet"] = {k: v for k, v in route.items() if k in ROUTE_MEMORY and (v or (v is False and k == "has_prescription"))}
        if payload.get("allergy_asked"):
            turn["question_allergie"] = allergy_check.labels_of(payload["allergy_asked"])
        if payload.get("prescription_asked"):
            turn["question_ordonnance"] = payload["prescription_asked"]
        turns.append(turn)
    return turns


def reply(text: str, history: list[dict], profile: dict | None, location: dict | None = None) -> tuple[str, dict]:
    if crisis.in_crisis(text):
        return crisis.crisis_reply(text), {"type": "crisis", "route": None, "result": None,
                                                         "written_by": "template"}
    turns = recent_turns(history)
    route = route_message(text, previous_medicine(history), turns)
    route["tried_is_new"] = bool(route.get("tried")) and route.get("tried") != previous_value(history, "tried")
    allergies = allergy_check.stated_allergies(profile, history, route)
    route["allergies"] = allergies
    if allergies:
        profile = {**(profile or {}), "allergies": allergies}
    draft, result = answer(route, profile if has_profile(profile) else None, text, location)
    if result and route["intent"] not in SMALL_TALK:
        result = allergy_check.review(result, allergies, history)
        result = prescription_check.review(result, route, history)
        if result.get("prescription_filter"):
            draft = replies.symptom_reply(result, route.get("tried_is_new", True))
        draft = allergy_check.with_allergy_notes(draft, result)
        draft = prescription_check.with_prescription_notes(draft, result)
    draft = replies.elide(draft)
    content, written = (writer.write(text, route, result, draft, turns)
                        if result and route["intent"] not in SMALL_TALK + EXACT_REPLIES else (draft, False))
    payload = {"type": route["intent"], "route": route, "result": result, "written_by": "llm" if written else "template"}
    if result and result.get("allergy_question"):
        payload["allergy_asked"] = result["allergy_question"]["families"]
    if result and result.get("prescription_question"):
        payload["prescription_asked"] = result["prescription_question"]["brands"]
    if result and result.get("prescription_filter"):
        payload["prescription_filtered"] = True
    return content, payload
