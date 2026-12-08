import random
import re

from badil.labels import brand_of, dose_key, short_name

WHO = {"pharmacist": "votre pharmacien", "doctor": "votre médecin"}
THANKS = ("merci", "chokran", "choukran", "yaatik", "ya3tik", "3aychek", "aychek", "شكرا", "يعطيك")
DARIJA_HELLO = ("aslema", "asslema", "ahla", "salam", "sba7", "sbah", "labes", "عسلامة", "السلام", "اهلا", "أهلا")
GREETINGS = (
    "Bonjour ! Je suis Badil. Comment puis-je vous aider aujourd'hui : un médicament introuvable, trop cher, ou une "
    "question sur sa notice ?",
    "Bonjour et bienvenue ! Dites-moi quel médicament vous cherchez ou ce qui vous inquiète, et je regarde ça avec vous.",
)
THANKS_REPLIES = (
    "Avec plaisir ! N'hésitez pas si vous avez une autre question sur un médicament.",
    "Je vous en prie ! Prenez soin de vous, et revenez quand vous voulez.",
    "De rien ! Si un autre médicament vous pose problème, je suis là.",
)
ABOUT = (
    "Je suis Badil (بديل, « l'alternative » en arabe), un assistant qui aide les patients en Tunisie à s'y retrouver "
    "dans leurs médicaments. Concrètement, je peux :\n"
    "• trouver un remplaçant quand un médicament est en rupture, en vous disant s'il faut l'accord du pharmacien ou "
    "du médecin ;\n"
    "• trouver un équivalent exact moins cher ;\n"
    "• vous présenter les différentes versions d'un médicament, ou en comparer deux ;\n"
    "• proposer des médicaments remboursés pour un symptôme ;\n"
    "• répondre à vos questions à partir de la notice officielle.\n"
    "Mes sources : la liste des médicaments remboursés de la CNAM, dawi.tn pour les ruptures signalées et les notices "
    "officielles (BDPM). Je ne remplace pas votre pharmacien ni votre médecin : vérifiez toujours avec eux."
)
OFF_TOPIC = (
    "Je suis spécialisé dans les médicaments en Tunisie, donc je ne peux pas vous aider sur ce sujet. Par contre, je "
    "peux trouver un remplaçant à un médicament en rupture, un équivalent moins cher, comparer deux médicaments ou "
    "répondre à une question sur une notice."
)
MAX_INDICATION = 160


def join_words(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " et " + words[-1]


def lower_first(text: str) -> str:
    return text[:1].lower() + text[1:] if text else text


def after_colon(note: str) -> str:
    return note.split(" : ", 1)[1] if " : " in note else note


def unresolved_reply(result: dict, query: str | None) -> str | None:
    asked = result.get("query") or query or "ce nom"
    if result.get("status") == "did_you_mean" or result.get("decision") == "did_you_mean":
        return f"Je ne suis pas sûr d'avoir reconnu « {asked} ». Vous pensiez à l'un de ceux-ci ?"
    if result.get("status") == "not_found" or result.get("decision") == "not_found":
        return (f"Je ne trouve pas « {asked} » parmi les médicaments remboursés en Tunisie. Pouvez-vous vérifier "
                "l'orthographe, ou me donner le nom exact écrit sur la boîte ?")
    return None


def refusal_reason(result: dict) -> str:
    if result.get("excluded_for_patient") and result.get("patient_warnings"):
        return "les équivalents disponibles sont déconseillés dans votre situation d'après leur notice officielle"
    if "evidence_for" not in result:
        return "je ne trouve aucun équivalent dans la liste des médicaments remboursés"
    return "le seul remplaçant possible contient une autre molécule et je n'ai pas sa notice de sécurité"


def green_reply(result: dict, medicine: str, substitute: str) -> str:
    same = "même molécule, même dosage, même forme"
    if result.get("reason") == "cheaper":
        text = f"{medicine} est disponible, mais vous pouvez payer moins cher : {substitute} est exactement le même médicament ({same})"
        if result.get("price_change"):
            text += f", et il revient {result['price_change']}"
        if result.get("substitute_price_dt") is not None:
            text += f" ({result['substitute_price_dt']} DT la boîte)"
        return text + "."
    opener = random.choice([f"Bonne nouvelle : {substitute} peut remplacer {medicine}.",
                            f"Pas d'inquiétude, {substitute} peut remplacer {medicine}."])
    return (f"{opener} C'est la {same} : le pharmacien peut vous le donner directement, sauf si l'ordonnance "
            "indique « non substituable ».")


def substitute_reply(result: dict) -> str:
    medicine = short_name(result.get("medicine"))
    decision = result.get("decision")
    if decision == "not_needed":
        return (f"Bonne nouvelle : {medicine} n'est pas signalé en rupture sur dawi.tn, vous devriez le trouver en "
                "pharmacie. Je n'ai pas d'équivalent moins cher à vous proposer, donc pas besoin de changer.")
    if decision == "refuse":
        return (f"Je préfère être prudent : je ne peux pas vous proposer de remplaçant sûr pour {medicine}, car "
                f"{refusal_reason(result)}. Parlez-en à votre médecin, il pourra adapter le traitement.")
    if result.get("tier") != "green":
        return result.get("explanation", "")
    text = green_reply(result, medicine, short_name(result.get("substitute")))
    warnings = result.get("patient_warnings") or []
    if warnings:
        text += f" Attention, pour votre situation la notice officielle indique : {after_colon(warnings[0])}"
        text += " (détails ci-dessous)." if len(warnings) > 1 else ""
    else:
        notes = result.get("safety_notes") or []
        if notes:
            text += f" Point d'attention : {lower_first(notes[0])}."
    who = WHO.get(result.get("requires_validation"))
    if who:
        text += f" Par précaution, faites valider ce changement par {who}."
    return text


def cheaper_reply(result: dict, max_price: float | None) -> str:
    medicine = short_name(result["medicine"])
    options = result.get("alternatives") or []
    if not options:
        limit = f" sous {max_price:g} DT" if max_price else ""
        return (f"{medicine} fait déjà partie des moins chers : je n'ai pas trouvé d'équivalent exact moins "
                f"cher{limit}.")
    best = options[0]
    text = (f"Oui, vous pouvez payer moins cher ! {short_name(best['brand_name'])} est l'équivalent exact de "
            f"{medicine} et revient {best['saving']} ({best['public_price_dt']} DT la boîte).")
    others = len(options) - 1
    if others:
        text += f" J'ai trouvé {others} autre{'s' if others > 1 else ''} option{'s' if others > 1 else ''}, listée{'s' if others > 1 else ''} ci-dessous."
    return text + " Demandez-le simplement à votre pharmacien."


def symptom_reply(result: dict) -> str:
    extra = " J'ajoute quelques produits de parapharmacie, mais leur description vient du vendeur." \
        if result.get("parapharmacy") else ""
    topic = result.get("understood_as") or result.get("question")
    if result["status"] != "found":
        return (f"Je n'ai pas trouvé de médicament remboursé qui corresponde à « {topic} ». Le plus sûr est d'en "
                f"parler à votre pharmacien.{extra}")
    return (f"Voici des médicaments remboursés indiqués en cas de {topic}. Ce n'est pas une prescription : certains "
            "demandent une ordonnance, et votre pharmacien vous dira lequel vous convient. Consultez un médecin si "
            f"ça dure ou s'aggrave.{extra}")


def leaflet_reply(result: dict) -> str:
    medicine = short_name(result.get("medicine"))
    if result["status"] == "no_leaflet":
        return (f"Je n'ai pas la notice officielle de {medicine}, donc je ne peux pas vous répondre avec certitude. "
                "Votre pharmacien pourra vous renseigner.")
    if "section" in result:
        return f"Voici la rubrique « {lower_first(result['section'])} » de la notice officielle de {medicine}."
    missing = result.get("missing_words") or []
    if missing:
        return (f"La notice de {medicine} ne parle pas directement de {join_words(missing)}. Je vous montre les "
                "passages les plus proches, mais pour une réponse sûre, demandez à votre pharmacien.")
    return random.choice([f"Voici ce que dit la notice officielle de {medicine} à ce sujet :",
                          f"D'après la notice officielle de {medicine}, voici les passages qui répondent à votre question :"])


def indication_summary(indication: str) -> str:
    text = re.sub(r"\s+", " ", indication).strip(" -•.")
    first = re.split(r"(?<=\.)\s", text)[0].rstrip(".")
    if len(first) > MAX_INDICATION:
        first = first[:MAX_INDICATION].rsplit(" ", 1)[0] + "…"
    return lower_first(first)


def lookup_reply(result: dict) -> str:
    card = result["medicine"]
    name = short_name(card["brand_name"])
    text = f"{name} contient {card['active_ingredient'].lower()}."
    if card.get("indication"):
        text += f" Il est indiqué pour : {indication_summary(card['indication'])}."
    if card.get("public_price_dt") is not None:
        text += f" Il coûte {card['public_price_dt']} DT et figure sur la liste des médicaments remboursés par la CNAM."
    if card.get("cnam_prior_authorization"):
        text += " Son remboursement demande un accord préalable de la CNAM."
    if card.get("out_of_stock") is False:
        text += " Il n'est pas signalé en rupture sur dawi.tn."
    elif card.get("out_of_stock"):
        text += " Attention, il est signalé en rupture sur dawi.tn."
    return text


def is_thanks(text: str) -> bool:
    lowered = text.lower()
    return any(word in lowered for word in THANKS)


def is_greeting(text: str) -> bool:
    words = text.lower().replace("!", " ").replace(",", " ").split()
    return bool(words) and len(words) <= 4 and (
        any(w in DARIJA_HELLO for w in words) or words[0] in ("bonjour", "bonsoir", "salut", "hello", "coucou", "slt"))


def greeting_reply(text: str) -> str:
    if any(word in text.lower() for word in DARIJA_HELLO):
        return ("Aslema, ahla bik ! Je suis Badil, je suis là pour vous aider avec vos médicaments (je réponds en "
                "français). Quel médicament vous pose problème ?")
    return random.choice(GREETINGS)


def thanks_reply() -> str:
    return random.choice(THANKS_REPLIES)


def ordered(values: list[str], key=None) -> list[str]:
    return sorted(dict.fromkeys(v for v in values if v), key=key)


def dose_order(dose: str) -> float:
    key = dose_key(dose) or ""
    try:
        return float(key.split()[0].replace(",", "."))
    except ValueError:
        return float("inf")


def range_reply(result: dict) -> str:
    items, total = result["presentations"], result["total"]
    brand = brand_of(result["medicine"])
    plural = "s" if total > 1 else ""
    text = f"{brand} existe en {total} présentation{plural} remboursée{plural}"
    ingredients = [i.lower() for i in result["ingredients"]]
    if len(ingredients) == 1:
        text += f", toutes à base de {ingredients[0]}."
    else:
        counts = {i: sum(p["active_ingredient"].lower() == i for p in items) for i in ingredients}
        main = max(counts, key=counts.get)
        others = [i for i in ingredients if i != main]
        text += (f". La plupart sont à base de {main}, mais certaines contiennent d'autres molécules "
                 f"({join_words(others)}) : ce ne sont pas les mêmes médicaments.")
    doses = ordered([p["dose"] for p in items], key=dose_order)
    forms = ordered([p["form"] for p in items])
    changes = []
    if len(doses) > 1:
        changes.append(f"le dosage ({join_words(doses)})")
    if len(forms) > 1:
        changes.append(f"la forme ({join_words(forms)})")
    if changes:
        text += f" Ce qui change entre elles : {' et '.join(changes)}."
    out = sum(p["out_of_stock"] is True for p in items)
    if out:
        text += f" {out} {'sont signalées' if out > 1 else 'est signalée'} en rupture sur dawi.tn."
    if total > len(items):
        text += f" Je vous montre les {len(items)} premières ci-dessous."
    return text + " Le bon choix dépend de l'âge, du poids et de la prescription : votre pharmacien vous dira laquelle prendre."


def compare_reply(result: dict) -> str:
    a, b = result["medicines"]
    first, second = short_name(a["brand_name"]), short_name(b["brand_name"])
    if result["same_medicine"]:
        return f"{first} et {second} désignent le même produit."
    if result["same_ingredient"]:
        text = f"{first} et {second} contiennent la même molécule ({a['active_ingredient'].lower()})"
        differences = []
        if not result["same_dose"]:
            differences.append(f"le dosage ({a['dose'] or '?'} contre {b['dose'] or '?'})")
        if not result["same_form"]:
            differences.append(f"la forme ({a['form'] or '?'} contre {b['form'] or '?'})")
        text += f". La différence : {' et '.join(differences)}." if differences else ", au même dosage et sous la même forme."
        if result["tier"] == "green":
            text += " Ce sont des équivalents stricts : le pharmacien peut remplacer l'un par l'autre."
        elif result["tier"] == "yellow":
            text += " Ils peuvent se remplacer, mais avec l'avis du pharmacien car la posologie peut changer."
        elif differences:
            text += " Ils ne s'échangent pas directement : demandez à votre pharmacien."
    else:
        text = (f"Ce ne sont pas les mêmes médicaments : {first} contient {a['active_ingredient'].lower()} et "
                f"{second} contient {b['active_ingredient'].lower()}.")
        text += (" Ils sont de la même famille, mais on ne remplace pas l'un par l'autre sans l'avis du médecin."
                 if result["tier"] == "orange" else " Ne remplacez pas l'un par l'autre sans avis médical.")
    if result.get("cheaper"):
        text += f" Côté prix, {short_name(result['cheaper'])} revient moins cher par unité."
    return text
