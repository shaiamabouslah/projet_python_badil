from datetime import UTC, datetime, timedelta
from itertools import pairwise

import pytest

from badil.crawl.bdpm import parse_rcp_sections
from badil.crawl.tunisiepara import split_sections
from badil.embedding.chunks import split_text, word_windows
from badil.safety.patient import assess
from badil.tribunal.graph import price_change, stock_label

LONG_TABLE = " ".join(f"Affection{i} fréquent rare" for i in range(400))
PROSE = " ".join(f"Phrase numéro {i} sur les effets du médicament." for i in range(120))


@pytest.mark.parametrize("text", [LONG_TABLE, PROSE, PROSE + " " + LONG_TABLE, "court."])
@pytest.mark.parametrize("size", [500, 1000])
def test_split_text_keeps_every_word_within_limit(text, size):
    chunks = split_text(text, size)
    assert all(len(c) <= size for c in chunks)
    assert all(a != b for a, b in pairwise(chunks))
    covered = {w for c in chunks for w in c.split()}
    assert all(w in covered for w in text.split())


def test_word_windows_splits_on_spaces():
    parts = word_windows(LONG_TABLE, 300)
    assert " ".join(parts) == LONG_TABLE
    assert all(len(p) <= 300 for p in parts)


def test_split_sections_reads_headers_and_inline_labels():
    lines = [
        "VITAL FERSANG 60 GÉLULES", "Complément alimentaire riche en fer.", "INDICATIONS", "Prévention de la carence",
        "COMPOSITION PAR GELLULE", "50 mg de Fer", "Conseils d’utilisation: 1 gélule le matin",
        "Précautions d'emploi", "Ne pas dépasser la dose", "Découvrez toute la gamme VITAL",
    ]
    sections = split_sections(lines, "Vital fersang 60 gélules")
    assert sections == {
        "description": "Complément alimentaire riche en fer.",
        "indications": "Prévention de la carence",
        "composition": "50 mg de Fer",
        "usage": "1 gélule le matin",
        "precautions": "Ne pas dépasser la dose",
    }


def test_long_sentence_starting_with_keyword_is_not_a_header():
    line = "Utilisation quotidienne recommandée pour les peaux sèches et sensibles, matin et soir, sur peau propre et sèche."
    assert split_sections([line], "x") == {"description": line}


RCP_HTML = """<div id="tabpanel-rcp-panel">
<p class="AmmAnnexeTitre1">4. DONNEES CLINIQUES</p>
<p class="AmmAnnexeTitre2">4.8. Effets indésirables</p>
<p class="AmmAnnexeTitre3">Affections gastro-intestinales :</p>
<p>Nausées fréquentes.</p>
<p>4.9. Surdosage</p>
<p>Lavage gastrique.</p>
<p>Posologie : 1. Adultes, voir rubrique 4.2.</p>
<p class="AmmAnnexeTitre1">5. PROPRIETES PHARMACOLOGIQUES</p>
<p>5.1. Propriétés pharmacodynamiques</p>
<p>Inhibiteur sélectif. Redirection vers le haut de page</p>
</div>"""


def test_rcp_sections_stop_at_unstyled_headings():
    sections = parse_rcp_sections(RCP_HTML)
    assert sections["side_effects"] == "Affections gastro-intestinales : Nausées fréquentes."
    assert sections["overdose"] == "Lavage gastrique. Posologie : 1. Adultes, voir rubrique 4.2."
    assert "PROPRIETES" not in sections["overdose"] and "Redirection" not in sections["overdose"]


LEAFLET = {
    "pregnancy": "L'utilisation est contre-indiquée pendant la grossesse. L'allaitement est possible.",
    "contraindications": "Hypersensibilité.",
    "posology": "Chez l'enfant de moins de 6 ans, utiliser la forme buvable.",
}


def test_allergy_blocks_candidate():
    candidate = {"active_ingredient": "AMOXICILLINE", "sub_class": "Pénicillines"}
    result = assess(candidate, LEAFLET, {"allergies": ["pénicilline"]})
    assert result["blocked"] and result["needs_doctor"]


def test_pregnancy_strong_wording_needs_doctor():
    result = assess({"active_ingredient": "X"}, LEAFLET, {"pregnant": True})
    assert result["needs_doctor"] and any("grossesse" in w for w in result["warnings"])


def test_missing_leaflet_escalates_to_doctor():
    result = assess({"active_ingredient": "X"}, None, {"breastfeeding": True})
    assert result["needs_doctor"] and not result["blocked"]


def test_young_child_gets_form_warning():
    result = assess({"active_ingredient": "X", "tier": "yellow"}, LEAFLET, {"age_years": 4})
    assert result["needs_doctor"] and any("forme galénique" in w for w in result["warnings"])


def test_no_profile_means_no_checks():
    assert assess({"active_ingredient": "X"}, None, None) == {"blocked": False, "needs_doctor": False, "warnings": []}


def test_stock_label_marks_stale_checks():
    old = (datetime.now(UTC) - timedelta(days=5)).isoformat()
    label = stock_label({"out_of_stock": False, "dawi_checked_at": old, "stock_match": "verified"})
    assert label.startswith("non signalé en rupture") and "à confirmer en pharmacie" in label and "à reconfirmer" in label
    assert "inconnue" in stock_label({"out_of_stock": None})


@pytest.mark.parametrize("ratio, basis, expected", [
    (0.8, "unit", "20 % moins cher par unité"),
    (1.25, "box", "25 % plus cher par boîte"),
    (1.0, "unit", "même prix par unité"),
])
def test_price_change(ratio, basis, expected):
    assert price_change({"price_ratio": ratio, "price_basis": basis}) == expected


def test_short_passage_needs_a_shared_word():
    from badil.retrieval.passages import is_relevant, stems
    query = stems("constipation")
    assert not is_relevant("Hyperthyroidies.", query, False, 0.61)
    assert is_relevant("TRAITEMENT SYMPTOMATIQUE DES DIARRHEES.", stems("diarrhée"), False, 0.40)
    assert is_relevant("Traitement de courte durée des troubles du transit intestinal chez l'adulte et l'enfant.",
                       query, False, 0.62)
