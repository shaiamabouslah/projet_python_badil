from badil import service
from badil.api import replies, writer

ANTIBIOTIC = {"pct_code": "1", "brand_name": "AZIX 500mg Comp pell Bt 3", "active_ingredient": "AZITHROMYCINE",
              "therapeutic_class": "INFECTIOLOGIE", "public_price": 9.0, "out_of_stock": False}
LOZENGE = {"pct_code": "2", "brand_name": "LYSOPAINE Comp a sucer Bt 18", "active_ingredient": "LYSOZYME",
           "therapeutic_class": "STOMATOLOGIE", "public_price": 4.0, "out_of_stock": False}


def search(monkeypatch, medicines):
    passages = [{"text": "angine, pharyngite", "sources": [{"pct_code": m["pct_code"]}]} for m in medicines]
    monkeypatch.setattr(service, "search_indications", lambda *a, **k: {"results": passages, "search_text": "angine"})
    monkeypatch.setattr(service, "get_medicines", lambda codes: {m["pct_code"]: m for m in medicines})
    monkeypatch.setattr(service, "parapharmacy_for", lambda *a, **k: [])
    return service.medicines_for_symptom("mal de gorge", search_text="mal de gorge, angine")


def test_anti_infectives_are_marked_and_listed_last(monkeypatch):
    result = search(monkeypatch, [ANTIBIOTIC, LOZENGE])
    assert [(m["brand_name"][:5], m["needs_doctor"]) for m in result["medicines"]] == [("LYSOP", False), ("AZIX ", True)]
    text = replies.symptom_reply(result)
    assert "uniquement sur ordonnance" in text and "AZIX" in text.upper()


def test_only_anti_infectives_says_so_first(monkeypatch):
    text = replies.symptom_reply(search(monkeypatch, [ANTIBIOTIC]))
    assert "(anti-infectieux : antibiotiques" in text and "uniquement sur ordonnance" in text


def test_sedatives_and_strong_painkillers_are_doctor_only(monkeypatch):
    sedative = {"pct_code": "3", "brand_name": "LIBRAX Comp Enrobe Bt30", "active_ingredient": "CLIDINIUM + CHLORDIAZEPOXIDE",
                "therapeutic_class": "GASTRO-ENTEROLOGIE", "public_price": 6.0, "out_of_stock": False}
    result = search(monkeypatch, [sedative, ANTIBIOTIC, LOZENGE])
    assert [m["brand_name"][:5] for m in result["medicines"]] == ["LYSOP", "LIBRA", "AZIX "]
    text = replies.symptom_reply(result)
    assert "sédatif ou antidouleur fort, uniquement sur ordonnance" in text and "anti-infectieux, uniquement" in text
    assert service.needs_doctor({"active_ingredient": "TRAMADOL + PARACETAMOL"})
    assert service.needs_doctor({"active_ingredient": "ALPRAZOLAM"})
    assert not service.needs_doctor({"active_ingredient": "ACETAZOLAMIDE"})
    assert not service.needs_doctor({"active_ingredient": "PARACETAMOL"})


def test_writer_must_mention_the_doctor_for_anti_infectives(monkeypatch):
    result = search(monkeypatch, [ANTIBIOTIC])
    route = {"intent": "symptom"}
    assert writer.required_words(route, result) == ["ordonnance|médecin|medecin|doctor|prescription|طبيب|وصفة"]
    assert writer.required_words(route, search(monkeypatch, [LOZENGE])) == []


def test_stomach_complaints_never_get_anti_inflammatories(monkeypatch):
    from badil import service
    found = {"search_text": "douleur abdominale", "results": [
        {"text": "Douleurs du tube digestif.", "sources": [{"pct_code": "1"}]},
        {"text": "Douleurs digestives et rhumatismales.", "sources": [{"pct_code": "2"}]}]}
    medicines = {"1": {"pct_code": "1", "brand_name": "DEBRICOL", "active_ingredient": "TRIMEBUTINE", "out_of_stock": False},
                 "2": {"pct_code": "2", "brand_name": "NOVAFEN", "active_ingredient": "IBUPROFEN", "out_of_stock": False}}
    monkeypatch.setattr(service, "search_indications", lambda *a, **k: found)
    monkeypatch.setattr(service, "get_medicines", lambda codes: {c: medicines[c] for c in codes})
    monkeypatch.setattr(service, "self_administered", lambda m: True)
    monkeypatch.setattr(service, "medicine_card", lambda m: {"brand_name": m["brand_name"]})
    monkeypatch.setattr(service, "medtn_citation", lambda m: None)
    result = service.medicines_for_symptom("douleur abdominale")
    assert [m["brand_name"] for m in result["medicines"]] == ["DEBRICOL"]


def rank(monkeypatch, rows, question, for_child=False):
    found = {"search_text": question, "results": [{"text": text, "sources": [{"pct_code": m["pct_code"]}]} for m, text in rows]}
    monkeypatch.setattr(service, "search_indications", lambda *a, **k: found)
    monkeypatch.setattr(service, "get_medicines", lambda codes: {m["pct_code"]: m for m, _ in rows})
    monkeypatch.setattr(service, "parapharmacy_for", lambda *a, **k: [])
    result = service.medicines_for_symptom(question, search_text=question, for_child=for_child)
    return [m["brand_name"].split()[0] for m in result["medicines"]]


def medicine(code, name, ingredient, prescription="none"):
    return {"pct_code": code, "brand_name": name, "active_ingredient": ingredient, "prescription": prescription,
            "public_price": 5.0, "out_of_stock": False}


def test_acute_before_background_and_over_the_counter_first(monkeypatch):
    rows = [(medicine("1", "PIZOFEN Comp", "PIZOTIFENE", "list_2"), "Traitement de fond de la migraine."),
            (medicine("2", "RELPAX Comp", "ELETRIPTAN", "list_1"), "Traitement aigu des crises de migraine."),
            (medicine("3", "ALGESIC Comp", "PARACETAMOL"), "Douleurs aiguës.")]
    assert rank(monkeypatch, rows, "migraine") == ["ALGESIC", "RELPAX", "PIZOFEN"]
    assert rank(monkeypatch, rows, "traitement de fond de la migraine")[0] == "PIZOFEN"


def test_hormones_need_a_doctor_and_adults_get_adult_forms(monkeypatch):
    rows = [(medicine("1", "ESTIMA Caps", "PROGESTERONE"), "Troubles des règles."),
            (medicine("2", "EFFERALGAN Suppo Jeune Enf.", "PARACETAMOL"), "Douleurs."),
            (medicine("3", "ADOL Comp", "PARACETAMOL"), "Douleurs.")]
    assert rank(monkeypatch, rows, "règles douloureuses") == ["ADOL", "EFFERALGAN", "ESTIMA"]
    assert service.doctor_reason({"active_ingredient": "DYDROGESTERONE"}) == "hormone"
