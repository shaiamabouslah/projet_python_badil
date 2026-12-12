from badil.api import writer

FACTS = {"status": "found", "medicines": [{"brand_name": "ALGESIC Comp Sec 500 mg Bt 20", "public_price_dt": 2.365}]}


def test_writer_keeps_grounded_text(monkeypatch):
    monkeypatch.setattr(writer, "ask", lambda *a, **k: "Pour la migraine, Algesic coûte 2,365 DT : voyez la fiche.")
    text, written = writer.write("migraine pas cher", {"intent": "symptom"}, FACTS, "brouillon")
    assert written and text.startswith("Pour la migraine")


def test_writer_falls_back_on_invented_brand_or_price(monkeypatch):
    monkeypatch.setattr(writer, "ask", lambda *a, **k: "Prenez du Doliprane, il coûte 2,365 DT.")
    assert writer.write("migraine", {"intent": "symptom"}, FACTS, "brouillon") == ("brouillon", False)
    monkeypatch.setattr(writer, "ask", lambda *a, **k: "Algesic coûte 1 DT.")
    assert writer.write("migraine", {"intent": "symptom"}, FACTS, "brouillon") == ("brouillon", False)


def test_writer_must_keep_combination_warning(monkeypatch):
    result = {"medicines": [], "shared_ingredients": ["paracetamol"], "same_medicine": False}
    monkeypatch.setattr(writer, "ask", lambda *a, **k: "Les deux contiennent du paracétamol.")
    assert writer.write("diff ?", {"intent": "compare"}, result, "brouillon")[1] is False
    monkeypatch.setattr(writer, "ask", lambda *a, **k: "Les deux contiennent du paracétamol : ne les prenez pas ensemble.")
    assert writer.write("diff ?", {"intent": "compare"}, result, "brouillon")[1] is True


def test_writer_falls_back_when_llm_fails():
    assert writer.write("x", {"intent": "symptom"}, FACTS, "brouillon") == ("brouillon", False)


def test_writer_accepts_rounded_prices_and_strips_markdown(monkeypatch):
    monkeypatch.setattr(writer, "ask", lambda *a, **k: "Algesic coûte environ *2,37 DT*.")
    assert writer.write("migraine", {"intent": "symptom"}, FACTS, "brouillon") == ("Algesic coûte environ 2,37 DT.", True)
