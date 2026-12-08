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
