import pytest

from badil.api import replies


@pytest.mark.parametrize("name, short", [
    ("APROVEL Comp Pell 150 MG BT 90", "Aprovel 150 mg"),
    ("IRIVEL 150MG Comp Pell Sec BT 90", "Irivel 150 mg"),
    ("SMACTYL 3 gr Pdre P Susp Or BT 30 Sachets", "Smactyl 3 g"),
    ("UNISIA 8 mg/5 mg COMP. BT 30", "Unisia 8 mg/5 mg"),
    ("MONO-TILDIEM LP 300 MG Gelule LP Bt 28", "Mono-Tildiem 300 mg"),
    ("ALLERGYFAST (ex FENADEX) 120mg Comp Pell Bt 15", "Allergyfast 120 mg"),
    ("PENI-V 1000 000 UI Com Pell Séc Bt 12", "Peni-V 1000000 UI"),
    ("ECAZIDE Comp  Sec BT 28", "Ecazide"),
])
def test_short_name(name, short):
    assert replies.short_name(name) == short


def green(**extra):
    return {"decision": "approve", "tier": "green", "medicine": "APROVEL Comp Pell 150 MG BT 90",
            "substitute": "IRIVEL 150MG Comp Pell Sec BT 90", "requires_validation": None, **extra}


def test_green_cheaper_compares_unit_price_not_box_price():
    text = replies.substitute_reply(green(reason="cheaper", substitute_price_dt=58.02, medicine_price_dt=107.77,
                                          price_change="46 % moins cher par unité"))
    assert "Irivel 150 mg" in text and "46 % moins cher par unité" in text and "107.77" not in text


def test_patient_warning_and_validation_are_spoken():
    text = replies.substitute_reply(green(reason="out_of_stock", requires_validation="doctor",
                                          patient_warnings=["Grossesse (notice officielle) : « Déconseillé. »"]))
    assert "« Déconseillé. »" in text and "votre médecin" in text


def test_refusal_explains_why():
    excluded = {"decision": "refuse", "medicine": "AMLOR 5mg Gel Bt 30", "excluded_for_patient": ["X"],
                "patient_warnings": ["w"], "evidence_for": []}
    assert "déconseillés dans votre situation" in replies.substitute_reply(excluded)
    assert "aucun équivalent" in replies.substitute_reply({"decision": "refuse", "medicine": "AMLOR 5mg Gel Bt 30"})


def test_cheaper_and_leaflet_replies():
    found = {"medicine": "APROVEL Comp Pell 150 MG BT 90", "alternatives": [
        {"brand_name": "IRBESAR Comp Sec 150 MG BT 30", "public_price_dt": 21.275, "saving": "41 % moins cher par unité"},
        {"brand_name": "IRIVEL Comp Pell Sec 150 MG BT 30", "public_price_dt": 21.275, "saving": "41 % moins cher par unité"},
    ]}
    text = replies.cheaper_reply(found, None)
    assert "Irbesar 150 mg" in text and "1 autre option" in text
    assert "sous 10 DT" in replies.cheaper_reply({"medicine": "AMLOR 5mg Gel", "alternatives": []}, 10.0)
    leaflet = {"status": "found", "medicine": "AMLOR 5mg Gel Bt 30", "missing_words": ["alcool", "café"]}
    assert "ne parle pas directement de alcool et café" in replies.leaflet_reply(leaflet)


def presentation(name, ingredient="PARACETAMOL", dose="1 g", form="comprimé", out=False):
    return {"brand_name": name, "active_ingredient": ingredient, "dose": dose, "form": form, "out_of_stock": out}


def test_range_reply_lists_what_changes():
    items = [presentation("DOLIPRANE 1000 mg Comp", dose="1000 mg"),
             presentation("DOLIPRANE 500 mg Gél", dose="500 mg", form="gélule"),
             presentation("DOLIPRANE 150 mg Suppo", dose="150 mg", form="suppositoire", out=True)]
    result = {"medicine": "DOLIPRANE 1000 mg Comp", "ingredients": ["PARACETAMOL"], "presentations": items, "total": 3}
    text = replies.range_reply(result)
    assert "3 présentations" in text and "paracetamol" in text
    assert "150 mg, 500 mg et 1000 mg" in text
    assert "1 est signalée en rupture" in text


def test_range_reply_warns_about_other_molecules():
    items = [presentation("DOLIPRANE 1000 mg Comp"), presentation("DOLIPRANE 500 mg Comp"),
             presentation("DOLIPRANE CODEINE Comp", ingredient="PARACETAMOL + CODEINE")]
    result = {"medicine": "DOLIPRANE 1000 mg Comp", "ingredients": ["PARACETAMOL", "PARACETAMOL + CODEINE"],
              "presentations": items, "total": 3}
    assert "ce ne sont pas les mêmes médicaments" in replies.range_reply(result)


def compared(a, b, **flags):
    base = {"same_medicine": False, "same_ingredient": True, "same_dose": True, "same_form": True, "tier": None,
            "cheaper": None}
    return {"medicines": [a, b], **base, **flags}


def test_compare_reply_same_molecule_and_different_molecule():
    a = presentation("DOLIPRANE 1000 mg Comp", dose="1000 mg")
    b = presentation("EFFERALGAN 1 g Comp Efferv", dose="1 g", form="comprimé effervescent")
    text = replies.compare_reply(compared(a, b, same_form=False, tier="yellow", cheaper=b["brand_name"]))
    assert "même molécule (paracetamol)" in text and "la forme" in text and "avis du pharmacien" in text
    assert "Efferalgan 1 g revient moins cher" in text
    c = presentation("ADVIL 400 mg Comp", ingredient="IBUPROFENE", dose="400 mg")
    text = replies.compare_reply(compared(a, c, same_ingredient=False, same_dose=False))
    assert text.startswith("Ce ne sont pas les mêmes médicaments") and "ibuprofene" in text


def test_small_talk_detection():
    assert replies.is_thanks("Merci beaucoup !") and replies.is_greeting("Bonjour")
    assert not replies.is_greeting("bonjour je cherche un substitut au doliprane 1000 en rupture")
    assert "Badil" in replies.ABOUT


def test_about_reply_greets_back():
    assert replies.about_reply("bonjour, tu es qui ?").startswith("Bonjour ! Je suis Badil")
    assert replies.about_reply("aslema chkoun enti").startswith("Aslema !")
    assert replies.about_reply("qui es-tu ?") == replies.ABOUT


def symptom_result(**extra):
    base = {"status": "found", "understood_as": "migraine, céphalée", "max_price": None, "tried": None,
            "tried_ingredient": None, "medicines": [{"brand_name": "A"}, {"brand_name": "B"}]}
    return {**base, **extra}


def test_symptom_reply_is_natural_and_uses_context():
    text = replies.symptom_reply(symptom_result(max_price=10.0, tried="MOMENT 200mg Comp Bt 20",
                                                tried_ingredient="IBUPROFENE"))
    assert "migraine" in text and "moins de 10 DT" in text and "Moment 200 mg (ibuprofene)" in text
    assert "indiqué" not in text
    raw = replies.symptom_reply(symptom_result(understood_as="je ne sais pas j'ai l'habitude de prendre le moment 10"))
    assert "je ne sais pas" not in raw and "ce problème" in raw


def test_symptom_reply_over_budget_and_not_covered():
    over = replies.symptom_reply(symptom_result(status="over_budget", max_price=5.0,
                                                cheapest={"brand_name": "PIZOTIFENE SIMED 0,25 mg/5ml", "public_price_dt": 9.04}))
    assert "moins de 5 DT" in over and "9.04 DT" in over
    none = replies.symptom_reply(symptom_result(status="not_covered", understood_as="toux"))
    assert "toux" in none and "sans ordonnance" in none


def test_elision():
    assert replies.elide("La notice de Aprovel ne parle pas de alcool") == "La notice d'Aprovel ne parle pas d'alcool"
    assert replies.elide("Que il prenne le enfant") == "Qu'il prenne l'enfant"
    assert replies.elide("de 10 DT, le Doliprane") == "de 10 DT, le Doliprane"


def test_child_note_and_tried_once():
    child = replies.symptom_reply(symptom_result(for_child=True))
    assert "Pour un enfant" in child and "poids" in child
    again = replies.symptom_reply(symptom_result(tried="MOMENT 200mg", tried_ingredient="IBUPROFENE"), mention_tried=False)
    assert "ne vous a pas soulagé" not in again


def test_compare_reply_partial_overlap_warns_against_combining():
    a = presentation("DOLIPRANE Comp 500mg Bt 16", dose="500 mg")
    b = presentation("PANADOL EXTRA  Comp  Bt 8", ingredient="PARACETAMOL+CAFEINE", dose=None)
    text = replies.compare_reply(compared(a, b, same_ingredient=False, same_dose=False, shared_ingredients=["paracetamol"],
                                          only_first=[], only_second=["cafeine"]))
    assert text.startswith("Les deux contiennent du paracetamol, mais Panadol Extra contient en plus de la cafeine")
    assert "ne les prenez jamais ensemble" in text and "dose de paracetamol" in text
    assert "Ne remplacez pas" not in text


def test_partitive_articles():
    assert replies.partitive("PARACETAMOL") == "du paracetamol"
    assert replies.partitive("CAFEINE") == "de la cafeine"
    assert replies.partitive("IBUPROFENE") == "de l'ibuprofene"
    assert replies.partitive("PARACETAMOL", "de") == "de paracetamol"


def product_result(status="found", products=None, **extra):
    base = {"status": status, "product": "gel nettoyant", "condition": "acné, peau grasse", "max_price": 45.0,
            "total": 2, "products": products or []}
    return {**base, **extra}


def test_product_reply_names_type_need_and_budget():
    items = [{"name": "Cytol clean gel nettoyant", "price_dt": 25.0, "in_stock": True},
             {"name": "HYFAC gel nettoyant", "price_dt": 36.2, "in_stock": False}]
    text = replies.product_reply(product_result(products=items))
    assert text.startswith("Voici 2 gels nettoyants pour acné à moins de 45 DT")
    assert "tunisiepara.com" in text and "1 était en rupture" in text and "efficacité" in text


def test_product_reply_over_budget_gives_cheapest():
    text = replies.product_reply(product_result("over_budget", max_price=5.0,
                                                cheapest={"name": "HYDRA gel nettoyant", "price_dt": 9.6}))
    assert "aucun gel nettoyant pour acné à moins de 5 DT" in text and "HYDRA gel nettoyant, à 9.6 DT" in text
