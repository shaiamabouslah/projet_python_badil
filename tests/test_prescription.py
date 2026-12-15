from badil.api import prescription_check as rx
from badil.linking.build import prescription_of


def symptom(*items):
    return {"status": "found", "medicines": [{"brand_name": b, "prescription": p} for b, p in items]}


RESULT = symptom(("ALGESIC Comp 500 mg Bt 20", "none"), ("PIZOFEN Comp 0.5mg Bt 30", "list_1"))
ROUTE = {"intent": "symptom", "has_prescription": None}


def test_tableau_maps_to_prescription_status():
    assert [prescription_of(x) for x in ("A", "C", "B", "Non  Tableau", "Aucun tableau", "O", None)] == \
        ["list_1", "list_2", "narcotic", "none", "none", None, None]


def test_asks_once_then_filters_on_no():
    asked = rx.review(RESULT, ROUTE, [])
    assert asked["prescription_question"]["brands"] == ["PIZOFEN Comp 0.5mg Bt 30"]
    assert "Avez-vous une ordonnance" in rx.with_prescription_notes("Voici.", asked)
    history = [{"role": "assistant", "payload": {"prescription_asked": ["PIZOFEN Comp 0.5mg Bt 30"]}}]
    assert "prescription_question" not in rx.review(RESULT, ROUTE, history)
    filtered = rx.review(RESULT, {**ROUTE, "has_prescription": False}, history)
    assert [m["brand_name"] for m in filtered["medicines"]] == ["ALGESIC Comp 500 mg Bt 20"]
    assert "je retire Pizofen" in rx.with_prescription_notes("Voici.", filtered)


def test_all_prescribed_sends_to_the_doctor_and_yes_keeps_everything():
    only_rx = symptom(("PIZOFEN Comp 0.5mg Bt 30", "list_1"))
    kept = rx.review(only_rx, {**ROUTE, "has_prescription": False}, [])
    assert kept["medicines"] == only_rx["medicines"] and "consulter un médecin" in rx.with_prescription_notes("", kept)
    assert rx.review(RESULT, {**ROUTE, "has_prescription": True}, []) == RESULT
    assert rx.review(RESULT, {**ROUTE, "intent": "substitute"}, []) == RESULT
