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


def test_out_of_stock_called_available_and_missing_prescription_question_are_caught():
    from badil.api import writer
    result = {"status": "found", "prescription_question": {"brands": ["RELPAX Comp Enr 40mg Bt 2"]},
              "medicines": [{"brand_name": "CAFENOL Comp Séc Bt 20", "availability": "signalé en rupture sur dawi.tn"}]}
    route = {"intent": "symptom", "language": "fr"}
    facts = writer.facts_of(result)
    bad = writer.grounding_issues("CAFENOL est disponible. Relpax existe sur ordonnance.", facts, "migraine", route, result)
    assert "stock_contradiction:cafenol" in bad and "missing_question:ordonnance" in bad
    good = writer.grounding_issues("CAFENOL est signalé en rupture. Avez-vous une ordonnance pour Relpax ?",
                                   facts, "migraine", route, result)
    assert good == []


def test_prescription_medicines_called_over_the_counter_are_caught():
    from badil.api import writer
    result = {"status": "found", "medicines": [
        {"brand_name": "ROMPALGINE Comp 400 mg/50 mg/20 mg", "prescription": "list_1"},
        {"brand_name": "DOLVEN Gelule 200 mg Bt 20", "prescription": "none"}]}
    route = {"intent": "symptom", "language": "fr"}
    facts = writer.facts_of(result)
    assert "false_otc:groupe" in writer.grounding_issues(
        "Essayez Rompalgine ou Dolven. Ces produits sont en vente libre.", facts, "dents", route, result)
    assert "false_otc:rompalgine" in writer.grounding_issues(
        "Rompalgine se vend sans ordonnance.", facts, "dents", route, result)
    assert writer.grounding_issues("Dolven se vend sans ordonnance ; Rompalgine demande une ordonnance.",
                                   facts, "dents", route, result) == []
    assert "20" in writer.plain_numbers("moins de 20 dinars") and "84.33" in writer.plain_numbers("84,330")
