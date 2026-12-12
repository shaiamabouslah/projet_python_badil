import pytest

from badil.crawl.bdpm import same_ingredients, words
from badil.labels import dose_in, form_of
from badil.linking.build import dose_and_form, leaflet_fits, name_strength, same_presentation
from badil.scorer.features import same_strength

DOLIPRANE_SACHET = {"dosage": "125 mg", "form": "Poudre pour solution orale", "indication": "Douleur",
                    "laboratory": "SANOFI"}


@pytest.mark.parametrize("name, medtn, expected", [
    ("DOLIPRANE  Comp Sec 1gr  Bt 8", DOLIPRANE_SACHET, False),
    ("ACNETA 5 Gelule 5MG BT 10", {"dosage": "40 mg", "form": "Gélule"}, False),
    ("ZANTAC Comp 150mg Bt 20", {"dosage": "50 MG", "form": "Solution injectable"}, False),
    ("ABBOTICINE Susp Or.200mg/5ml Fl 60ml", {"dosage": "200 MG", "form": "Poudre p. suspension orale"}, True),
    ("GANFORT Collyre 0.3mg/5mg/ml  Fl 3 ml", {"dosage": "0.3 mg/ml", "form": "Collyre"}, True),
    ("OTOFA Gttes Auric 2.6% Fl 10ml", {"dosage": None, "form": "Gouttes auriculaires"}, True),
    ("ECLARAN 5 % Gel Der Tbe 45 gr", {"dosage": "5%", "form": "Gel dermique"}, True),
    ("ABILICARE 10 MG COMP BT 30", {}, False),
])
def test_same_presentation(name, medtn, expected):
    assert same_presentation(name, medtn) is expected


def test_name_is_authority_for_dose_and_form():
    assert dose_and_form("DOLIPRANE  Comp Sec 1gr  Bt 8", DOLIPRANE_SACHET, False) == ("1g", "comprimé")
    assert dose_and_form("UCIDERM Crème Derm 2% Tb 15gr", {"dosage": "2%", "form": "Crème"}, True) == ("2%", "Crème")
    assert dose_and_form("AERIUS 0.5mg/ml Sol Buv Fl 150ml", {"dosage": "0.5 mg/ml", "form": "Sirop"}, True) \
        == ("0.5mg", "Sirop")


@pytest.mark.parametrize("name, expected", [
    ("DOLIPRANE  Comp Sec 1gr  Bt 8", "1g"),
    ("NIPRAL 275 275 MG Comp Pell BT 10", "275mg"),
    ("LOVENOX 8000 UI Sol Inj Bt 2 Ser /08ml", "8000UI"),
    ("VIT D3 200 000UI/ML SOL INJ IM ET ORALE BT 1 AMP/1ML", None),
    ("DACUROSE Collyre Bt 10/10ml", None),
])
def test_name_strength(name, expected):
    assert name_strength(name) == expected


@pytest.mark.parametrize("name, denomination, expected", [
    ("CURACNE  40 mg Caps Molle Bt 30", "CONTRACNE 20 mg, capsule molle", False),
    ("ENOMERAL 40 Gel Gastro resistrante 40 MG FL 7", "ESOMEPRAZOLE ALMUS 40 mg, gélule gastro-résistante", True),
    ("DOLIPRANE  Comp Sec 1gr  Bt 8", "PARACETAMOL AHCL 1000 mg, comprimé", True),
    ("LEVOTHYROX Comp Sec 25 µG Bt 30", "L-THYROXIN HENNING 50 microgrammes, comprimé sécable", False),
])
def test_leaflet_fits(name, denomination, expected):
    assert leaflet_fits(name, denomination) is expected


def test_labels_parsing():
    assert dose_in("NIPRAL 275 275 MG Comp Pell BT 10") == "275 mg"
    assert dose_in("METFORMINE 1 000 mg Comp") == "1000 mg"
    assert form_of("ECLARAN 5 % Gel Der Tbe 45 gr") == "gel"
    assert form_of("INICOX 2 200 MG GEL BT 20") == "gélule"


@pytest.mark.parametrize("ingredient, substances, expected", [
    ("ACIDE VALPROIQUE", [["ACIDE ACÉTYLSALICYLIQUE"]], False),
    ("ACIDE VALPROIQUE", [["ACIDE CARGLUMIQUE"]], False),
    ("ACIDE VALPROIQUE", [["VALPROATE DE SODIUM", "ACIDE VALPROÏQUE"]], True),
    ("CHLORHEXIDINE", [["CHLORHYDRATE D'AMOROLFINE", "AMOROLFINE BASE"]], False),
    ("INSULINE HUMAINE", [["ANTITHROMBINE HUMAINE"]], False),
    ("CALCIUM", [["CALCIUM (CARBONATE DE)", "CALCIUM ÉLÉMENT"]], True),
    ("POLYVIDONE IODEE", [["POVIDONE IODÉE"]], True),
    ("AMOXICILLINE+ACIDE CLAVULANIQUE", [["AMOXICILLINE TRIHYDRATÉE"], ["CLAVULANATE DE POTASSIUM"]], True),
])
def test_same_ingredients(ingredient, substances, expected):
    composition = [set().union(*(words(s) for s in link)) for link in substances]
    assert same_ingredients(ingredient, composition) is expected


@pytest.mark.parametrize("ingredient, substances", [
    ("GONADOTROPHINE CHORIONIQUE", [["CHORIOGONADOTROPINE ALFA"]]),
    ("GINKGO BILOBA", [["GINKGO (EXTRAIT DE)"]]),
])
def test_same_ingredients_synonyms(ingredient, substances):
    assert same_ingredients(ingredient, [set().union(*(words(s) for s in link)) for link in substances])


@pytest.mark.parametrize("a, b, expected", [
    ("ADOL 1000 mg Comp Sec Bt 8", "DOLIPRANE Comp Sec 1gr Bt 8", True),
    ("DIGOXINE NATIVELLE Comp 0.250 MG BT 30", "DIGOXINE NIHFI Comp Sec 0.250 mg Bt 20", True),
    ("AMOCLAN Pdre P Sus Or 1 GR/125MG BT 24 Sach", "AUGMENTIN Enf. 100 mgr/12.5mg/ml Pdre P Susp Or Fl", False),
    ("PENAMOX Sirop 250mg Fl 100ml", "CLAMOXYL Sirop 125mg Fl 60ml", False),
    ("CALMACIDE Comp à Sucer Bt 24", "RENNIE SANS SUCRE Comp à Croquer BT 36", False),
])
def test_green_needs_the_same_known_strength(a, b, expected):
    assert same_strength(a, b) is expected
