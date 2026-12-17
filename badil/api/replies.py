import random
import re

from badil.labels import brand_of, dose_key, short_name

WHO = {"pharmacist": "votre pharmacien", "doctor": "votre médecin"}
THANKS = ("merci", "chokran", "choukran", "yaatik", "ya3tik", "3aychek", "aychek", "شكرا", "يعطيك")
DARIJA_HELLO = ("aslema", "asslema", "ahla", "salam", "sba7", "sbah", "labes", "عسلامة", "السلام", "اهلا", "أهلا")
GREETINGS = (
    "Bonjour ! Je suis Badil. Comment puis-je vous aider aujourd'hui : un médicament introuvable, trop cher, ou une "
    "question sur sa notice ?",
    "Bonjour et bienvenue ! Ici Badil, votre assistant médicaments. Dites-moi quel médicament vous cherchez ou ce qui "
    "vous inquiète, et je regarde ça avec vous.",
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
HELLO_WORDS = ("bonjour", "bonsoir", "salut", "hello", "hi", "coucou", "slt")
MAX_INDICATION = 160
MAX_TOPIC = 40


def join_words(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " et " + words[-1]


def lower_first(text: str) -> str:
    return text[:1].lower() + text[1:] if text else text


def after_colon(note: str) -> str:
    return note.split(" : ", 1)[1] if " : " in note else note


def unresolved_reply(result: dict, query: str | None) -> str | None:
    asked = result.get("query") or query or "ce nom"
    if result.get("status") == "did_you_mean" or result.get("decision") == "did_you_mean":
        return (f"Je ne trouve pas « {asked} » tel quel parmi les médicaments remboursés en Tunisie : il n'y est "
                "peut-être pas vendu sous ce nom. S'il s'agit d'une faute de frappe, vous pensiez peut-être à l'un "
                "de ceux-ci (vérifiez bien, ce sont des médicaments différents) :")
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


def topic_of(result: dict) -> str:
    understood = (result.get("understood_as") or "").split(",")[0].strip()
    return lower_first(understood) if understood and len(understood) <= MAX_TOPIC else "ce problème"


ELISION_RE = re.compile(r"\b([dD]e|[lL]e|[qQ]ue) ([aeiouyéèêàâAEIOUYÉÈÊÀÂ])")


def elide(text: str) -> str:
    return ELISION_RE.sub(lambda m: f"{m.group(1)[:-1]}'{m.group(2)}", text)


def doctor_groups(medicines: list[dict]) -> dict[str, list[str]]:
    groups = {}
    for medicine in medicines:
        groups.setdefault(medicine.get("doctor_reason") or "anti-infectieux", []).append(short_name(medicine["brand_name"]))
    return groups


def doctor_kinds(medicines: list[dict]) -> str:
    kinds = {"anti-infectieux": "anti-infectieux : antibiotiques, antifongiques ou antiviraux",
             "sédatif ou antidouleur fort": "sédatifs ou antidouleurs forts",
             "hormone": "traitements hormonaux"}
    return " ; ".join(kinds.get(reason, reason) for reason in doctor_groups(medicines))


def price_text(value: float) -> str:
    return f"{value:g} DT"


def plural(words: str) -> str:
    return " ".join(w if w.endswith(("s", "x")) or w in ("de", "pour", "à") else w + "s" for w in words.split())


def product_reply(result: dict) -> str:
    kind, budget = result["product"].lower(), result.get("max_price")
    need = (result.get("condition") or "").split(",")[0].strip().lower()
    suffix = f" pour {need}" if need else ""
    under = f" à moins de {price_text(budget)}" if budget else ""
    if result["status"] == "found":
        count = len(result["products"])
        out = count - sum(1 for p in result["products"] if p.get("in_stock"))
        name = plural(kind) if count > 1 else kind
        text = (f"Voici {count} {name}{suffix}{under}, vendus sur tunisiepara.com : touchez un produit pour voir sa "
                "page et l'acheter. Je ne peux pas juger de leur efficacité ; je mets en premier ceux qui sont faits "
                f"pour ce problème, puis les moins chers.")
        if out == count:
            text += " Attention : tous étaient en rupture au dernier relevé."
        elif out:
            text += f" {out} {'était' if out == 1 else 'étaient'} en rupture au dernier relevé."
        if result.get("total", 0) > count:
            text += f" Il y en a {result['total']} dans ce budget ; je vous montre les plus adaptés."
    elif result["status"] == "over_budget":
        cheapest = result.get("cheapest")
        text = f"Je n'ai trouvé aucun {kind}{suffix}{under}."
        if cheapest:
            text += f" Le moins cher que je connais est {cheapest['name']}, à {price_text(cheapest['price_dt'])}."
    else:
        text = f"Je n'ai pas trouvé de {kind}{suffix} sur tunisiepara.com."
    return text + (" Si le problème est important ou dure, un dermatologue ou votre pharmacien pourra vous proposer "
                   "un traitement.")


def symptom_reply(result: dict, mention_tried: bool = True) -> str:
    topic, budget = topic_of(result), result.get("max_price")
    tried = ""
    if result.get("tried") and mention_tried:
        molecule = f" ({result['tried_ingredient'].lower()})" if result.get("tried_ingredient") else ""
        tried = (f"Comme {short_name(result['tried'])}{molecule} ne vous a pas soulagé, je ne vous propose rien "
                 "avec la même molécule. ")
    para = " Plus bas, quelques produits de parapharmacie en vente libre (non remboursés)." \
        if result.get("parapharmacy") else ""
    if result["status"] == "over_budget":
        cheapest = result.get("cheapest")
        cheapest_text = (f" Le moins cher que j'ai trouvé est {short_name(cheapest['brand_name'])} à "
                         f"{price_text(cheapest['public_price_dt'])}.") if cheapest else ""
        return (f"{tried}Je n'ai pas trouvé de médicament remboursé en cas de {topic} à moins de {price_text(budget)}."
                f"{cheapest_text} Votre pharmacien pourra aussi vous conseiller un produit sans ordonnance moins cher.{para}")
    if result["status"] != "found":
        return (f"{tried}Je n'ai trouvé aucun médicament remboursé par la CNAM en cas de {topic}. Pour ce genre de problème, "
                f"votre pharmacien peut souvent vous conseiller un produit sans ordonnance.{para}")
    count = len(result["medicines"])
    under = f" à moins de {price_text(budget)}" if budget else ""
    opening = f"En cas de {topic}, voici {count} médicament{'s' if count > 1 else ''} remboursé{'s' if count > 1 else ''}{under}."
    doctor = [m for m in result["medicines"] if m.get("needs_doctor")]
    if doctor and len(doctor) == count:
        opening = (f"En cas de {topic}, les médicaments remboursés que j'ai trouvés{under} "
                   f"({doctor_kinds(doctor)}) se prennent uniquement sur ordonnance, après avis d'un médecin.")
    elif doctor:
        opening += " " + " ".join(
            f"{join_words(list(dict.fromkeys(names)))} : {reason}, uniquement sur ordonnance, après avis d'un médecin."
            for reason, names in doctor_groups(doctor).items()) + " Je les ai mis en dernier."
    child = (" Pour un enfant, j'ai mis en premier les formes adaptées (sirop, sachet, suppositoire) ; la dose dépend "
             "de son âge et de son poids.") if result.get("for_child") else ""
    return (f"{tried}{opening}{child} Sous chaque nom, j'indique ce que dit sa fiche officielle. "
            f"{prescription_sentence(result['medicines'], doctor)} Votre pharmacien vous dira lequel vous convient. "
            f"Si ça dure ou s'aggrave, consultez un médecin.{para}")


def prescription_sentence(medicines: list[dict], doctor: list[dict]) -> str:
    prescribed = [short_name(m["brand_name"]) for m in medicines
                  if m.get("prescription") in ("list_1", "list_2", "narcotic") and m not in doctor]
    if all(m.get("prescription") == "none" for m in medicines):
        return "Tous se vendent sans ordonnance en Tunisie."
    if prescribed:
        names = join_words(list(dict.fromkeys(prescribed)))
        return f"{names} {'demandent' if len(set(prescribed)) > 1 else 'demande'} une ordonnance en Tunisie."
    return "Certains peuvent demander une ordonnance."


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
        any(w in DARIJA_HELLO for w in words) or words[0] in HELLO_WORDS)


def greeting_reply(text: str) -> str:
    if any(word in text.lower() for word in DARIJA_HELLO):
        return ("Aslema, ahla bik ! Je suis Badil, je suis là pour vous aider avec vos médicaments (je réponds en "
                "français). Quel médicament vous pose problème ?")
    return random.choice(GREETINGS)


def about_reply(text: str) -> str:
    first = text.lower().replace(",", " ").replace("!", " ").split()[:1]
    if first and (first[0] in HELLO_WORDS or first[0] in DARIJA_HELLO):
        return ("Aslema ! " if first[0] in DARIJA_HELLO else "Bonjour ! ") + ABOUT
    return ABOUT


def thanks_reply() -> str:
    return random.choice(THANKS_REPLIES)


def ordered(values: list[str], key=None, same=lambda v: v) -> list[str]:
    unique = {}
    for value in values:
        if value:
            unique.setdefault(same(value), value)
    return sorted(unique.values(), key=key)


def based_on(ingredient: str) -> str:
    return f"d'{ingredient}" if ingredient[:1] in "aeiouyéèh" else f"de {ingredient}"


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
    counts = {i: sum(p["active_ingredient"].lower() == i for p in items) for i in ingredients}
    main = max(counts, key=counts.get)
    if len(ingredients) == 1:
        text += f", toutes à base {based_on(main)}."
    else:
        others = [i for i in ingredients if i != main]
        text += (f". La plupart sont à base {based_on(main)}, mais certaines contiennent d'autres molécules "
                 f"({join_words(others)}) : ce ne sont pas les mêmes médicaments.")
    same_molecule = [p for p in items if p["active_ingredient"].lower() == main]
    doses = ordered([p["dose"] for p in same_molecule], key=dose_order, same=dose_key)
    forms = ordered([p["form"] for p in items])
    changes = []
    if len(doses) > 1:
        label = "le dosage" if len(ingredients) == 1 else f"le dosage en {main}"
        changes.append(f"{label} ({join_words(doses)})")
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


def partitive(ingredient: str, word: str = "") -> str:
    name = ingredient.lower()
    if name[:1] in "aeiouyéèh":
        article = "d'" if word == "de" else "de l'"
    elif name.startswith("vitamine") or name.endswith("e"):
        article = "de " if word == "de" else "de la "
    else:
        article = "de " if word == "de" else "du "
    return f"{article}{name}"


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
        text += " Ne les prenez pas ensemble : ce serait une double dose."
    elif result.get("shared_ingredients"):
        shared = join_words([partitive(i) for i in result["shared_ingredients"]])
        extras = [(name, result[key]) for name, key in ((first, "only_first"), (second, "only_second")) if result.get(key)]
        added = " et ".join(f"{name} contient en plus {join_words([partitive(i) for i in items])}" for name, items in extras)
        text = (f"Les deux contiennent {shared}, mais {added} : ce n'est donc pas exactement le même médicament. "
                f"Surtout, ne les prenez jamais ensemble, car vous doubleriez la dose {partitive(result['shared_ingredients'][0], 'de')}. "
                "Demandez à votre pharmacien lequel vous convient.")
    else:
        text = (f"Ce ne sont pas les mêmes médicaments : {first} contient {a['active_ingredient'].lower()} et "
                f"{second} contient {b['active_ingredient'].lower()}.")
    if not result["same_ingredient"] and not result.get("shared_ingredients"):
        text += (" Ils sont de la même famille, mais on ne remplace pas l'un par l'autre sans l'avis du médecin."
                 if result["tier"] == "orange" else " Ne remplacez pas l'un par l'autre sans avis médical.")
    if result.get("cheaper"):
        text += f" Côté prix, {short_name(result['cheaper'])} revient moins cher par unité."
    return text


def km_text(value: float) -> str:
    if value < 0.1:
        return "moins de 100 m"
    return f"{value:g} km".replace(".", ",") if value >= 1 else f"{round(value * 1000, -2):g} m"


def pharmacy_name(pharmacy: dict, kind: str = "pharmacie") -> str:
    return pharmacy["name"] if pharmacy["name"].lower() != kind else f"une {kind} (nom non renseigné)"


def pharmacy_reply(result: dict) -> str:
    status, kind = result["status"], result.get("kind", "pharmacie")
    if status == "need_location":
        return (f"Pour trouver la {kind} la plus proche, j'ai besoin de savoir où vous êtes : touchez « Partager ma "
                "position » ci-dessous, ou dites-moi votre ville ou votre quartier.")
    if status == "unknown_place":
        return (f"Je ne trouve pas « {result['place']} » dans ma liste de villes et de quartiers. Pouvez-vous me donner "
                "une ville proche, ou partager votre position ?")
    origin = result["origin"]
    where = "de vous" if origin["kind"] == "position" else f"du centre de {origin['name']}"
    if status == "none_near":
        closest = result["closest"]
        if closest is None:
            return f"Je ne connais aucune {kind} dans ma liste pour l'instant. {result['note']}"
        return (f"Je ne connais aucune {kind} à moins de {result['near_km']:g} km {where}. La plus proche dans ma "
                f"liste est {pharmacy_name(closest, kind)}, à {km_text(closest['distance_km'])}. {result['note']}")
    first = result["pharmacies"][0]
    address = f" ({first['address']})" if first.get("address") else ""
    others = len(result["pharmacies"]) - 1
    more = f" J'en indique {others} autre{'s' if others > 1 else ''} ci-dessous." if others else ""
    return (f"La {kind} la plus proche {where} que je connaisse est {pharmacy_name(first, kind)}{address}, à "
            f"{km_text(first['distance_km'])}.{more} Touchez une adresse pour obtenir l'itinéraire. {result['note']}")


def schedule_reply(result: dict) -> str:
    status = result["status"]
    if status == "need_medicine":
        return "Bien sûr ! Quel médicament voulez-vous noter dans votre calendrier, et à quel rythme le prenez-vous ?"
    if status == "need_rhythm":
        return (f"D'accord pour {result['medicine']}. À quel rythme le prenez-vous, selon votre ordonnance ? Par exemple "
                "« 3 fois par jour pendant 7 jours » ou « 1 fois par jour, 10 jours par mois ».")
    count = len(result["events"])
    return (f"C'est prêt : {result['medicine']}, {result['summary']}. Touchez « Ajouter à Google Agenda » pour "
            f"{'chaque heure de prise' if count > 1 else 'le rappel'}, ou téléchargez le fichier pour votre agenda. "
            "Je note seulement le rythme que vous m'avez donné : en cas de doute, vérifiez-le avec votre ordonnance "
            "ou votre pharmacien.")
