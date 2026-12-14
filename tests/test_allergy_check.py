from badil.api import allergy_check, writer

AUGMENTIN = {"status": "found", "medicine": "AUGMENTIN 1gr/125mg Pdre Susp Or bt 12Sa",
             "alternatives": [{"brand_name": "CLAVOR 1 g/125 mg pdre.susp.or.sach.Bt/1"}]}
SYMPTOM = {"status": "found", "medicines": [
    {"brand_name": "ASPEGIC Pdre/Sol Or 500mg Sach Bt 20", "active_ingredient": "ACETYLSALICYLATE DE LYSINE"},
    {"brand_name": "DOLIPRANE Comp 500mg Bt 16", "active_ingredient": "PARACETAMOL"}]}


def test_asks_once_about_the_family_of_the_medicine():
    result = allergy_check.review(AUGMENTIN, [], [])
    assert result["allergy_question"]["families"] == ["penicillins"]
    assert "allergique aux pénicillines ?" in allergy_check.with_allergy_notes("Voici.", result)
    history = [{"role": "assistant", "content": "...", "payload": {"allergy_asked": ["penicillins"]}}]
    assert "allergy_question" not in allergy_check.review(AUGMENTIN, [], history)


def test_no_question_for_paracetamol():
    assert "allergy_question" not in allergy_check.review({"medicine": "DOLIPRANE Comp 500mg Bt 16"}, [], [])


def test_declared_allergy_warns_and_removes_from_symptom_lists():
    warned = allergy_check.review(AUGMENTIN, ["pénicilline"], [])
    assert {a["kind"] for a in warned["allergy_alerts"]} == {"contains"} and "allergy_question" not in warned
    note = allergy_check.with_allergy_notes("Bonne nouvelle : il est en stock.", warned)
    assert "Bonne nouvelle" not in note and "autre famille" in note
    filtered = allergy_check.review(SYMPTOM, ["aspirine"], [])
    assert [m["brand_name"][:5] for m in filtered["medicines"]] == ["DOLIP"]
    assert "je l'ai retiré de la liste" in allergy_check.with_allergy_notes("", filtered)


def test_allergies_come_from_profile_history_and_message():
    history = [{"role": "assistant", "content": "", "payload": {"route": {"allergies": ["aspirine"]}}}]
    stated = allergy_check.stated_allergies({"allergies": ["sulfamides"]}, history, {"allergies": ["pénicilline"]})
    assert stated == ["sulfamides", "aspirine", "pénicilline"]


def test_writer_rejects_wrong_language_and_invented_molecules():
    facts = '{"medicine": "SMECTA"}'
    route = {"intent": "symptom", "language": "ar"}
    assert writer.grounding_issues("Prenez du Smecta.", facts, "q", route, {}) == ["wrong_language"]
    assert writer.grounding_issues("خذ سمكتا", facts, "q", route, {}) == []
    assert writer.grounding_issues("خذ SMECTA", facts, "q", route, {}) == []
    issues = writer.grounding_issues("Prenez du paracetamol.", facts, "q", {"intent": "symptom", "language": "fr"}, {})
    assert issues == ["unknown_ingredient:paracetamol"]


def test_writer_must_ask_the_allergy_question():
    result = allergy_check.review(AUGMENTIN, [], [])
    assert writer.required_words({"intent": "cheaper"}, result) == [writer.ALLERGY_WORDS]


def test_tribunal_keeps_the_in_stock_answer_when_the_cheaper_option_is_excluded():
    from badil.tribunal import graph
    verdict = {"decision": "not_needed", "explanation": "AUGMENTIN est actuellement en stock.", "tier": None}
    assert graph.explain({"verdict": verdict})["verdict"]["explanation"] == "AUGMENTIN est actuellement en stock."
