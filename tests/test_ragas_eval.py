from types import SimpleNamespace

from badil.evaluation import ragas
from badil.evaluation.ragas import build_sample, finite_mean, reference_excerpt, summarize, user_input_for


def test_reference_excerpt_keeps_matching_sentence_and_neighbors():
    leaflet = {
        "warnings": "Take with food. Alcohol may increase drowsiness. Driving is not recommended.",
        "side_effects": "Nausea is common.",
    }
    excerpt = reference_excerpt(leaflet, r"alcool|alcohol")
    assert "Alcohol may increase drowsiness" in excerpt
    assert "Take with food" in excerpt
    assert "Nausea is common" not in excerpt


def test_reference_excerpt_falls_back_to_leaflet_text():
    leaflet = {"warnings": "No relevant warning here."}
    assert reference_excerpt(leaflet, r"missing") == "No relevant warning here."


def test_user_input_names_the_medicine():
    question = {"question": "Puis-je boire de l'alcool ?", "language": "fr"}
    assert user_input_for(question, "Xarelto 20 mg") == "Concernant Xarelto 20 mg : Puis-je boire de l'alcool ?"
    question["language"] = "ar"
    assert user_input_for(question, "Xarelto 20 mg") == "Xarelto 20 mg : Puis-je boire de l'alcool ?"


def test_summarize_reports_metric_means_and_per_language_scores():
    samples = [
        {"id": "1", "template": "alcool", "leaflet_key": "A|10mg|oral", "language": "fr",
         "user_input": "q1", "response": "a1", "reference": "r1", "retrieved_contexts": ["c1"]},
        {"id": "2", "template": "alcool", "leaflet_key": "A|10mg|oral", "language": "ar",
         "user_input": "q2", "response": "a2", "reference": "r2", "retrieved_contexts": ["c2"]},
    ]
    result = SimpleNamespace(scores=[
        {"faithfulness": 1.0, "answer_relevancy": 0.5},
        {"faithfulness": 0.0, "answer_relevancy": float("nan")},
    ])
    report = summarize(result, samples)
    assert report["n"] == 2
    assert report["metrics"]["faithfulness"] == 0.5
    assert report["metrics"]["answer_relevancy"] == 0.5
    assert report["by_language"]["fr"]["faithfulness"] == 1.0
    assert report["by_language"]["ar"]["answer_relevancy"] is None
    assert finite_mean([float("nan"), None]) is None


def test_build_sample_combines_retrieval_writer_output_and_reference(monkeypatch):
    monkeypatch.setattr(ragas.passages, "search_leaflet", lambda *args, **kwargs: {
        "results": [{"text": "Avoid alcohol.", "sources": [{"section": "warnings"}]}]
    })
    monkeypatch.setattr(ragas.writer, "generate", lambda *args, **kwargs: ("Ne buvez pas d'alcool.", "facts"))
    question = {"template": "alcool", "leaflet_key": "A|10mg|oral", "language": "fr",
                "question": "Puis-je boire de l'alcool ?", "pattern": r"alcool|alcohol"}
    medicine = {"brand_name": "A 10 mg", "pct_code": "1"}
    leaflet = {"warnings": "Alcohol may increase drowsiness."}
    sample = build_sample(question, 0, medicine, leaflet, top_k=3)
    assert sample["user_input"] == "Concernant A 10 mg : Puis-je boire de l'alcool ?"
    assert sample["response"] == "Ne buvez pas d'alcool."
    assert sample["retrieved_contexts"] == ["Avoid alcohol."]
    assert "Alcohol may increase drowsiness" in sample["reference"]


def test_load_samples_resumes_from_checkpoint(monkeypatch, tmp_path):
    questions_file = tmp_path / "questions.json"
    samples_file = tmp_path / "samples.json"
    questions_file.write_text('[{"leaflet_key": "a"}, {"leaflet_key": "b"}, {"leaflet_key": "c"}]',
                              encoding="utf-8")
    monkeypatch.setattr(ragas, "QUESTIONS_FILE", questions_file)
    monkeypatch.setattr(ragas, "SAMPLES_FILE", samples_file)

    def fake_build(limit, top_k, start=0, samples=None, checkpoint=None):
        samples = [] if samples is None else samples
        for position in range(start, min(limit, 3)):
            samples.append({"id": str(position)})
            if checkpoint:
                checkpoint(samples, position + 1)
        return samples, min(limit, 3)

    monkeypatch.setattr(ragas, "build_samples", fake_build)
    first = ragas.load_samples(2, 3, fresh=False)
    assert [sample["id"] for sample in first] == ["0", "1"]
    second = ragas.load_samples(3, 3, fresh=False)
    assert [sample["id"] for sample in second] == ["0", "1", "2"]
