from badil.labels import short_name

PRESCRIBED = ("list_1", "list_2", "narcotic")


def prescribed(result: dict) -> list[str]:
    return [m["brand_name"] for m in result.get("medicines") or [] if m.get("prescription") in PRESCRIBED]


def asked_before(history: list[dict]) -> bool:
    return any((message.get("payload") or {}).get("prescription_asked") for message in history)


def review(result: dict, route: dict, history: list[dict]) -> dict:
    if route.get("intent") != "symptom" or not result or result.get("status") != "found":
        return result
    answer = route.get("has_prescription")
    needed = prescribed(result)
    if answer is False and needed:
        free = [m for m in result["medicines"] if m.get("prescription") == "none"]
        said = any((message.get("payload") or {}).get("prescription_filtered") for message in history)
        return {**result, "medicines": free or result["medicines"],
                "prescription_filter": {"removed": needed if free else [], "all_prescribed": not free, "said": said}}
    if answer is None and needed and not asked_before(history):
        return {**result, "prescription_question": {"brands": needed}}
    return result


def names(brands: list[str]) -> str:
    shown = [short_name(b) for b in brands[:3]]
    return shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " et " + shown[-1]


def with_prescription_notes(draft: str, result: dict) -> str:
    applied = result.get("prescription_filter")
    if applied and applied.get("said"):
        applied = None
    if applied and applied["all_prescribed"]:
        draft = ("Tous les médicaments que j'ai trouvés pour ce problème demandent une ordonnance en Tunisie : il "
                 "faut consulter un médecin. " + draft)
    elif applied:
        draft = (f"Sans ordonnance, je retire {names(applied['removed'])} et je garde ceux que vous pouvez acheter "
                 "directement en pharmacie. " + draft)
    question = result.get("prescription_question")
    if question:
        plural = len(question["brands"]) > 1
        draft += (f" Une question : {names(question['brands'])} {'sont' if plural else 'est'} sur ordonnance en "
                  "Tunisie. Avez-vous une ordonnance de votre médecin ? Sinon, je vous montre seulement ceux en vente "
                  "libre.")
    return draft
