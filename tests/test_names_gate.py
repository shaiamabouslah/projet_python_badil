import pytest

from badil.retrieval.names import close_brand, confidence, edit_distance, ingredient_words


@pytest.mark.parametrize("a, b, distance", [
    ("aprovl", "aprovel", 1), ("zyrtek", "zyrtec", 1), ("doilprane", "doliprane", 1),
    ("advil", "diavil", 3), ("clarityne", "clarithro", 3),
])
def test_edit_distance(a, b, distance):
    assert edit_distance(a, b) == distance


def test_close_brand_accepts_typos_not_other_brands():
    assert close_brand(["aprovl"], "aprovel")
    assert close_brand(["augmantin"], "augmentin")
    assert close_brand(["efferalgen"], "efferalgan")
    assert not close_brand(["advil"], "diavil")
    assert not close_brand(["nurofen"], "adofen")
    assert not close_brand(["niflugel"], "nifluril")


def test_ingredient_words_skip_generic_words():
    assert ingredient_words("ACIDE CLAVULANIQUE + AMOXICILLINE") == {"clavulanique", "amoxicilline"}
    assert ingredient_words("SULFATE DE FER") == set()


def match(**flags):
    base = {"exact_brand": False, "close_brand": False, "ingredient_word": False, "skeleton_brand": False,
            "arabic_query": False, "lexical_score": 0.0, "dense_score": 0.0}
    return {**base, **flags}


def test_scores_alone_are_not_confident():
    assert confidence(match(lexical_score=0.46, dense_score=0.56)) == "uncertain"
    assert confidence(match(close_brand=True)) == "confident"
    assert confidence(match(ingredient_word=True)) == "confident"
    assert confidence(match(skeleton_brand=True, arabic_query=True)) == "confident"
    assert confidence(match()) == "not_found"
