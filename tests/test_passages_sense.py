from badil.retrieval import passages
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


def test_head_and_neck_cancer_is_not_a_headache():
    passage = "Psoriasis de l'adulte ; épithélioma de la tête et du cou ; carcinome bronchique."
    assert passages.other_sense("mal de tête", passage)
    assert not passages.other_sense("cancer de la tête et du cou", passage)


def test_digestive_queries_need_a_digestive_passage():
    query = passages.stems("douleur abdominale")
    assert not passages.is_relevant("Traitement des douleurs modérées à intenses de l'adulte.", query, True, 0.9)
    assert passages.is_relevant("Douleurs liées aux troubles fonctionnels du tube digestif.", query, True, 0.0)
    assert passages.is_relevant("Brûlures d'estomac et remontées acides.", passages.stems("mal au ventre"), False, 0.0)
    generic = "Traitement symptomatique de la fièvre et des douleurs légères à modérées de l'adulte."
    assert passages.is_relevant(generic, passages.stems("mal de tête"), False, 0.7)
