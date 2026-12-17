import json
import re
import sys

import numpy as np

from badil import llm
from badil.evaluation import leaflets, retrieval
from badil.evaluation.stats import bootstrap, mcnemar, with_interval
from badil.jsonl import read_jsonl
from badil.paths import EVAL_DIR, LEAFLETS_FILE
from badil.retrieval import passages
from badil.retrieval.lexical import SCORERS
from badil.retrieval.passages import tokenize

REPORT_FILE = EVAL_DIR / "lexical_report.json"
TOP_K = retrieval.TOP_K


def use(name: str) -> None:
    passages.LEXICAL = name
    passages.get_indication_index.cache_clear()
    passages.get_parapharmacy_index.cache_clear()


def symptom_rows(langs: tuple[str, ...]) -> dict[str, list[dict]]:
    cases = json.loads((EVAL_DIR / "symptom_queries.json").read_text(encoding="utf-8"))
    rows = {}
    for lang in langs:
        rows[lang] = []
        for case in cases:
            results = passages.search_indications(case["queries"][lang], TOP_K)["results"]
            flags = [retrieval.symptom_relevant(r, case["relevant"]) for r in results]
            rows[lang].append({"p5": sum(flags) / TOP_K, "hit5": any(flags)})
    return rows


def leaflet_rows(langs: tuple[str, ...]) -> dict[str, dict[str, list[dict]]]:
    leaflet_by_key = {l["key"]: l for l in read_jsonl(LEAFLETS_FILE)}
    questions = [q for q in json.loads(leaflets.QUESTIONS_FILE.read_text(encoding="utf-8")) if q["language"] in langs]
    keys = {q["leaflet_key"] for q in questions}
    chunks = leaflets.chunk_corpus(leaflet_by_key, keys, leaflets.KEPT_SIZE)
    vectors = leaflets.chunk_vectors([c["text"] for c in chunks])
    scorers = {name: scorer([c["text"] for c in chunks], tokenize) for name, scorer in SCORERS.items()}
    rows = {}
    for q in questions:
        search_text = leaflets.to_french(q["question"]) if q["language"] == "ar" else q["question"]
        regex = re.compile(q["pattern"], re.IGNORECASE)
        for method, order in leaflets.rankings(chunks, vectors, scorers, search_text, q["leaflet_key"]).items():
            rows.setdefault(method, []).append(leaflets.score(order, chunks, regex))
    return rows


def compare_symptoms(by_scorer: dict[str, dict[str, list[dict]]]) -> dict:
    report = {}
    for lang in next(iter(by_scorer.values())):
        report[lang] = {}
        for name, rows in by_scorer.items():
            summary = {"n": len(rows[lang])}
            with_interval(summary, "p5", [r["p5"] for r in rows[lang]])
            with_interval(summary, "hit5", [r["hit5"] for r in rows[lang]])
            report[lang][name] = summary
        diffs = [b["p5"] - t["p5"] for t, b in zip(by_scorer["tfidf"][lang], by_scorer["bm25"][lang])]
        report[lang]["bm25_minus_tfidf_p5"] = round(float(np.mean(diffs)), 3)
        report[lang]["bm25_minus_tfidf_p5_ci95"] = bootstrap(diffs)
        report[lang]["queries_better_worse_same"] = [sum(d > 0 for d in diffs), sum(d < 0 for d in diffs),
                                                     sum(d == 0 for d in diffs)]
    return report


def compare_leaflets(rows: dict[str, list[dict]]) -> dict:
    report = {method: leaflets.summarize(r) for method, r in rows.items()}
    hit1 = {method: [r["hit1"] for r in r_list] for method, r_list in rows.items()}
    report["mcnemar_hit1"] = {"hybrid_bm25_vs_hybrid_tfidf": mcnemar(hit1["hybrid_bm25"], hit1["hybrid"]),
                              "hybrid_bm25_vs_dense": mcnemar(hit1["hybrid_bm25"], hit1["dense"]),
                              "lexical_bm25_vs_lexical_tfidf": mcnemar(hit1["lexical_bm25"], hit1["lexical_tfidf"])}
    return report


def main() -> None:
    llm.use_backup = False
    langs = ("fr",) if "fr" in sys.argv[1:] else retrieval.SYMPTOM_LANGS
    leaflet_langs = tuple(retrieval.SYMPTOM_LANGS) if "all" in sys.argv[1:] else ("fr",)
    symptoms, answers, kept = {}, {}, passages.LEXICAL
    for name in SCORERS:
        use(name)
        symptoms[name] = symptom_rows(langs)
        answers[name] = retrieval.evaluate_answers() if langs == retrieval.SYMPTOM_LANGS else None
    use(kept)
    report = {"languages": list(langs), "symptoms": compare_symptoms(symptoms), "symptom_answers_filtered": answers,
              "leaflet_languages": list(leaflet_langs),
              "leaflets_1000_chars": compare_leaflets(leaflet_rows(leaflet_langs))}
    REPORT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
