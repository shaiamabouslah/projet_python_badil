from badil.retrieval.passages import other_sense

CARDIAC = "Traitement préventif des crises d'angine de poitrine : angor d'effort, angor spontané"
THROAT = "Infections respiratoires hautes (otite moyenne, sinusite, angine, pharyngite)"


def test_sore_throat_drops_the_cardiac_sense_of_angine():
    assert other_sense("mal de gorge, pharyngite, angine", CARDIAC)
    assert not other_sense("mal de gorge, pharyngite, angine", THROAT)


def test_cardiac_questions_keep_angina_passages():
    assert not other_sense("angine de poitrine, angor", CARDIAC)
    assert not other_sense("douleur thoracique cardiaque, angine", CARDIAC)
    assert not other_sense("hypertension", CARDIAC)
