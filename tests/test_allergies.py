import pytest

from badil.safety.allergies import conflicts
from badil.safety.patient import assess


@pytest.mark.parametrize("allergy, ingredient", [
    ("pénicilline", "AMOXICILLINE"),
    ("pénicilline", "AMOXICILLINE+ACIDE CLAVULANIQUE"),
    ("Pénicillines", "PHENOXYMETHYLPENICILLINE"),
    ("pénicilline", "FLUCLOXACILLINE"),
    ("Augmentin", "AMOXICILLINE"),
    ("aspirine", "ACETYLSALICYLATE DE LYSINE"),
    ("Aspégic", "ACIDE ACETYLSALICYLIQUE"),
    ("AINS", "IBUPROFEN"),
    ("anti-inflammatoires", "DICLOFENAC"),
    ("sulfamides", "SULFASALAZINE"),
    ("codéine", "PARACETAMOL+CODEINE"),
])
def test_declared_allergy_excludes_the_family(allergy, ingredient):
    assert conflicts(ingredient, [allergy])[0] == [allergy]


@pytest.mark.parametrize("allergy, ingredient", [
    ("pénicilline", "AZITHROMYCINE"),
    ("aspirine", "BETAMETHASONE+ACIDE SALICYLIQUE"),
    ("acide acétylsalicylique", "AMOXICILLINE+ACIDE CLAVULANIQUE"),
    ("ains", "PARACETAMOL"),
])
def test_unrelated_medicine_is_not_excluded(allergy, ingredient):
    assert conflicts(ingredient, [allergy]) == ([], [])


@pytest.mark.parametrize("allergy, ingredient, label", [
    ("pénicilline", "CEFIXIME", "céphalosporines"),
    ("aspirine", "IBUPROFEN", "anti-inflammatoires non stéroïdiens"),
])
def test_cross_reaction_calls_the_doctor_without_excluding(allergy, ingredient, label):
    assert conflicts(ingredient, [allergy]) == ([], [(allergy, [label])])
    verdict = assess({"active_ingredient": ingredient, "tier": "orange"}, None, {"allergies": [allergy]})
    assert not verdict["blocked"] and verdict["needs_doctor"]
    assert any(label in w for w in verdict["warnings"])


def test_assess_blocks_augmentin_for_penicillin_allergy():
    verdict = assess({"active_ingredient": "AMOXICILLINE+ACIDE CLAVULANIQUE", "sub_class": "ANTIBACTERIENS"}, None,
                     {"allergies": ["pénicilline"]})
    assert verdict["blocked"] and verdict["needs_doctor"]
