from badil.api import writer
from badil.evaluation.generation import slot_correct
from badil.evaluation.stats import bootstrap, interval, mcnemar, wilson


def test_wilson_bounds_perfect_and_empty_scores():
    assert wilson([1] * 82) == [0.955, 1.0]
    assert wilson([0] * 82)[0] == 0.0
    assert wilson([]) == [0.0, 0.0]


def test_interval_picks_bootstrap_for_fractions():
    low, high = interval([0.2, 0.4, 1.0, 0.6] * 5)
    assert low < 0.55 < high
    assert bootstrap([0.5] * 10) == [0.5, 0.5]


def test_slot_correct_matches_written_names_and_flags():
    assert slot_correct("medicine", "zyrtek", "Zyrtek 10mg")
    assert not slot_correct("medicine", None, "Doliprane")
    assert slot_correct("for_child", None, False)
    assert not slot_correct("max_price", 10, None)


def test_grounding_issues_name_the_reason():
    facts = '{"medicines": [{"brand_name": "ALGESIC", "public_price_dt": 2.365}]}'
    assert writer.grounding_issues("Algesic coûte 2,365 DT.", facts, "migraine", {"intent": "symptom"}, {}) == []
    issues = writer.grounding_issues("Algesic coûte 9 DT.", facts, "migraine", {"intent": "symptom"}, {})
    assert issues == ["unknown_price:9"]
    assert writer.grounding_issues("", facts, "x", {}, {}) == ["empty"]


def test_mcnemar_counts_only_disagreements():
    assert mcnemar([1, 0, 1], [1, 0, 1]) == 1.0
    assert mcnemar([1] * 10 + [0] * 5, [0] * 10 + [0] * 5) == 0.002
    assert mcnemar([1, 0] * 4, [0, 1] * 4) == 1.0
