from badil.embedding import index
from badil.evaluation import ragas_eval


def test_cases_cover_both_kinds_and_languages():
    cases = ragas_eval.build_cases()
    assert len(cases) == 2 * ragas_eval.CASES_PER_KIND
    assert len({c["id"] for c in cases}) == len(cases)
    for kind in ("leaflet", "symptom"):
        assert {c["lang"] for c in cases if c["kind"] == kind} == {"fr", "ar"}


def test_contexts_are_leaflet_passages_or_medicines():
    leaflet = {"passages": [{"section": "warnings", "text": "Évitez l'alcool."}]}
    symptom = {"medicines": [{"brand_name": "ASPIRINE 500", "active_ingredient": "ASPIRINE", "indication": "Douleurs."}]}
    assert ragas_eval.retrieved_contexts(leaflet) == ["Évitez l'alcool."]
    assert ragas_eval.retrieved_contexts(symptom) == ["ASPIRINE 500 (ASPIRINE) : Douleurs."]
    assert ragas_eval.retrieved_contexts({"text": "Section grossesse."}) == ["Section grossesse."]
    para = {"medicines": [], "parapharmacy": [{"name": "SPAGULIA", "matched_text": "constipation"}]}
    assert ragas_eval.retrieved_contexts(para) == ["SPAGULIA : constipation"]
    assert ragas_eval.retrieved_contexts({}) == []


def test_only_daily_limits_stop_the_judge():
    assert ragas_eval.judge_daily_limit(Exception("Limit 100, Used 100 requests per day (RPD)"))
    assert not ragas_eval.judge_daily_limit(Exception("tokens per minute (TPM)"))


def test_answer_relevancy_does_not_require_facts():
    row = {"facts": "", "contexts": []}
    assert not ragas_eval.metric_applicable("faithfulness", row)
    assert ragas_eval.metric_applicable("answer_relevancy", row)
    assert ragas_eval.metric_applicable("context_precision", row)


def test_summary_averages_scores_per_kind():
    answers = [{"id": "a", "kind": "leaflet", "lang": "fr", "written_by": "llm"},
               {"id": "b", "kind": "symptom", "lang": "ar", "written_by": "template"}]
    scores = [{"id": "a", "metric": "faithfulness", "value": 1.0},
              {"id": "b", "metric": "faithfulness", "value": 0.5}]
    report = ragas_eval.summarize(answers, scores)
    assert report["overall"]["faithfulness"] == 0.75
    assert report["by_kind"]["leaflet"]["faithfulness"] == 1.0
    assert report["overall"]["llm_written_rate"] == 0.5


def test_server_url_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("QDRANT_URL", "http://localhost:6333")
    assert index.server_url() == "http://localhost:6333"
    monkeypatch.setenv("QDRANT_URL", "")
    assert index.server_url() is None
