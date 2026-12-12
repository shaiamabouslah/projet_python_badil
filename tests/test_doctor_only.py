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
    assert "sont des anti-infectieux" in text


def test_writer_must_mention_the_doctor_for_anti_infectives(monkeypatch):
    result = search(monkeypatch, [ANTIBIOTIC])
    route = {"intent": "symptom"}
    assert writer.required_words(route, result) == ["ordonnance|médecin|medecin|doctor|prescription|طبيب|وصفة"]
    assert writer.required_words(route, search(monkeypatch, [LOZENGE])) == []
