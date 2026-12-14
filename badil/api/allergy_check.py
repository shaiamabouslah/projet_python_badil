import re

from badil.safety.allergies import brand_ingredients, conflicts, families, families_in
from badil.text import normalize

ASK_FAMILIES = ("penicillins", "cephalosporins", "carbapenems", "aspirin", "nsaids", "sulfonamides", "macrolides",
                "quinolones")
BRAND_KEYS = ("brand_name", "medicine", "substitute", "query")
WORD_RE = re.compile(r"[a-z][a-z-]+")


def ingredients_in(result) -> dict[str, str]:
    found = {}

    def walk(value):
        if isinstance(value, dict):
            if isinstance(value.get("brand_name"), str) and value.get("active_ingredient"):
                found.setdefault(value["brand_name"], normalize(value["active_ingredient"]))
            for key in BRAND_KEYS:
                name = value.get(key)
                if isinstance(name, str) and name not in found:
                    words = WORD_RE.findall(normalize(name))
                    if words and words[0] in brand_ingredients():
                        found[name] = brand_ingredients()[words[0]]
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(result)
    return found


def stated_allergies(profile: dict | None, history: list[dict], route: dict) -> list[str]:
    stated = list((profile or {}).get("allergies") or [])
    for message in history:
        stated += ((message.get("payload") or {}).get("route") or {}).get("allergies") or []
    stated += route.get("allergies") or []
    return list(dict.fromkeys(a for a in stated if a))


def asked_before(history: list[dict]) -> set[str]:
    return {family for message in history for family in (message.get("payload") or {}).get("allergy_asked") or []}


def alerts_for(ingredients: dict[str, str], allergies: list[str]) -> list[dict]:
    alerts = []
    for brand, ingredient in ingredients.items():
        excluded, cross_reactions = conflicts(ingredient, allergies)
        if excluded:
            alerts.append({"brand": brand, "allergy": ", ".join(excluded), "kind": "contains"})
        for allergy, labels in cross_reactions:
            alerts.append({"brand": brand, "allergy": allergy, "kind": "cross", "families": labels})
    return alerts


def question_for(ingredients: dict[str, str], history: list[dict]) -> list[str]:
    present = {family for ingredient in ingredients.values() for family in families_in(ingredient)}
    return [family for family in ASK_FAMILIES if family in present and family not in asked_before(history)]


def review(result: dict, allergies: list[str], history: list[dict]) -> dict:
    if not result:
        return result
    ingredients = ingredients_in(result)
    if allergies:
        alerts = alerts_for(ingredients, allergies)
        blocked = {a["brand"] for a in alerts if a["kind"] == "contains"}
        if blocked and isinstance(result.get("medicines"), list):
            result = {**result, "medicines": [m for m in result["medicines"] if m.get("brand_name") not in blocked]}
            alerts = [{**a, "removed": True} if a["brand"] in blocked else a for a in alerts]
        return {**result, "allergy_alerts": alerts} if alerts else result
    asked = question_for(ingredients, history)
    if not asked:
        return result
    return {**result, "allergy_question": {"families": asked, "labels": labels_of(asked)}}


def labels_of(family_keys: list[str]) -> list[str]:
    return [families()[key]["label"] for key in family_keys if key in families()]


def with_article(label: str) -> str:
    first = label.split()[0]
    if first.endswith("s"):
        return f"aux {label}"
    return f"à l'{label}" if first[0] in "aeiouyéè" else f"au {label}"


def question_text(question: dict) -> str:
    named = " ou ".join(with_article(label) for label in question["labels"])
    return f"Une question avant de le prendre : êtes-vous allergique {named} ? Dites-le-moi et je vérifierai pour vous."


def alert_text(alerts: list[dict]) -> str:
    sentences = []
    for alert in alerts:
        if alert["kind"] == "contains":
            action = "je l'ai retiré de la liste" if alert.get("removed") else "ne le prenez pas sans l'avis d'un médecin"
            sentences.append(f"Attention : vous avez déclaré une allergie ({alert['allergy']}) et {alert['brand']} en "
                             f"contient, {action}.")
        else:
            sentences.append(f"Prudence : {alert['brand']} appartient aux {', '.join(alert['families'])}, réaction "
                             f"croisée possible avec votre allergie ({alert['allergy']}) : demandez l'avis du médecin.")
    if any(alert["kind"] == "contains" for alert in alerts):
        sentences.append("Pour un traitement sans risque, demandez à votre médecin un médicament d'une autre famille.")
    return " ".join(dict.fromkeys(sentences))


def with_allergy_notes(draft: str, result: dict) -> str:
    alerts = result.get("allergy_alerts") or []
    if any(a["kind"] == "contains" and not a.get("removed") for a in alerts):
        return alert_text(alerts)
    if alerts:
        draft = f"{alert_text(alerts)} {draft}"
    if result.get("allergy_question"):
        draft = f"{draft} {question_text(result['allergy_question'])}"
    return draft
