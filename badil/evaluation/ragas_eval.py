import asyncio
import json
import math
import sys
import time
from collections import defaultdict

from groq import RateLimitError
from openai import AsyncOpenAI
from ragas.embeddings import BaseRagasEmbedding
from ragas.llms import llm_factory
from ragas.metrics.collections import AnswerRelevancy, ContextPrecisionWithoutReference, Faithfulness

from badil import llm
from badil.api import chat, writer
from badil.embedding.model import embed
from badil.evaluation.stats import with_interval
from badil.jsonl import append_jsonl, read_jsonl
from badil.labels import short_name
from badil.paths import EVAL_DIR, MEDICINES_FILE

RUNS_FILE = EVAL_DIR / "ragas_runs.jsonl"
REPORT_FILE = EVAL_DIR / "ragas_report.json"
JUDGE_MODEL = "openai/gpt-oss-20b"
GROQ_URL = "https://api.groq.com/openai/v1"
JUDGE_RETRIES = 6
JUDGE_MAX_TOKENS = 4096
JUDGE_OPTIONS = {"openai/gpt-oss-20b": {"reasoning_effort": "low"}, "qwen/qwen3.8-27b": {"reasoning_effort": "none"}}
CASES_PER_KIND = 10
SYMPTOM_PHRASINGS = ("fr_patient", "ar")
LANGUAGES = ("fr", "ar")
MINUTE_WAIT_SECONDS = 60
MAX_WAITS = 5
METRICS = ("faithfulness", "answer_relevancy", "context_precision")


class QuotaReached(Exception):
    pass


class LocalEmbeddings(BaseRagasEmbedding):
    def embed_text(self, text: str, **kwargs) -> list[float]:
        return embed([text])[0]

    async def aembed_text(self, text: str, **kwargs) -> list[float]:
        return embed([text])[0]


def leaflet_brands() -> dict[str, str]:
    brands = {}
    for medicine in read_jsonl(MEDICINES_FILE):
        if medicine.get("leaflet_key"):
            brands.setdefault(medicine["leaflet_key"], short_name(medicine["brand_name"]))
    return brands


def build_cases() -> list[dict]:
    brands = leaflet_brands()
    cases, templates = [], set()
    for question in json.loads((EVAL_DIR / "leaflet_questions.json").read_text(encoding="utf-8")):
        lang = LANGUAGES[len(cases) % 2]
        if len(cases) == CASES_PER_KIND or question["template"] in templates or question["language"] != lang:
            continue
        brand = brands.get(question["leaflet_key"])
        if not brand:
            continue
        templates.add(question["template"])
        cases.append({"id": f"leaflet-{question['template']}-{lang}", "kind": "leaflet", "lang": lang,
                      "message": f"{brand} : {question['question']}"})
    symptoms = json.loads((EVAL_DIR / "symptom_queries.json").read_text(encoding="utf-8"))
    for i, query in enumerate(symptoms[:CASES_PER_KIND]):
        phrasing = SYMPTOM_PHRASINGS[i % 2]
        cases.append({"id": f"symptom-{query['intent']}-{phrasing}", "kind": "symptom", "lang": phrasing[:2],
                      "message": query["queries"][phrasing]})
    return cases


def retrieved_contexts(result: dict) -> list[str]:
    if result.get("passages"):
        return [p["text"] for p in result["passages"]]
    if result.get("text"):
        return [result["text"]]
    medicines = [f"{m['brand_name']} ({m.get('active_ingredient') or ''}) : {m.get('indication') or ''}"
                 for m in result.get("medicines") or []]
    products = [f"{p['name']} : {p.get('matched_text') or ''}" for p in result.get("parapharmacy") or []]
    return medicines + products


rate_errors = []
_complete = llm.complete


def watched_complete(*args, **kwargs):
    try:
        return _complete(*args, **kwargs)
    except RateLimitError as error:
        rate_errors.append(error)
        raise


def answer_case(case: dict) -> dict:
    for _ in range(MAX_WAITS):
        rate_errors.clear()
        start = time.time()
        content, payload = chat.reply(case["message"], [], None)
        if not rate_errors:
            break
        if any(llm.daily_limit(error) for error in rate_errors):
            raise QuotaReached
        time.sleep(MINUTE_WAIT_SECONDS)
    else:
        raise QuotaReached
    result = payload["result"] or {}
    return {"stage": "answer", **case, "intent": payload["type"], "written_by": payload["written_by"],
            "seconds": round(time.time() - start, 2), "response": content,
            "facts": writer.facts_of(result) if result else "", "contexts": retrieved_contexts(result)}


def judge_daily_limit(error: Exception) -> bool:
    text = f"{error} {error.__cause__} {error.__context__}"
    return "(RPD)" in text or "(TPD)" in text


def make_metrics() -> dict:
    judge = llm_factory(JUDGE_MODEL, provider="openai", client=AsyncOpenAI(
        base_url=GROQ_URL, api_key=llm.get_client().api_key, max_retries=JUDGE_RETRIES),
        max_tokens=JUDGE_MAX_TOKENS, **JUDGE_OPTIONS.get(JUDGE_MODEL, {}))
    return {"faithfulness": Faithfulness(llm=judge),
            "answer_relevancy": AnswerRelevancy(llm=judge, embeddings=LocalEmbeddings()),
            "context_precision": ContextPrecisionWithoutReference(llm=judge)}


async def score(metric, name: str, row: dict) -> float | None:
    if name == "faithfulness":
        result = await metric.ascore(user_input=row["message"], response=row["response"], retrieved_contexts=[row["facts"]])
    elif name == "answer_relevancy":
        result = await metric.ascore(user_input=row["message"], response=row["response"])
    else:
        if not row["contexts"]:
            return None
        result = await metric.ascore(user_input=row["message"], response=row["response"],
                                     retrieved_contexts=row["contexts"])
    value = float(result.value)
    return None if math.isnan(value) else round(value, 4)


def metric_applicable(name: str, row: dict) -> bool:
    return name != "faithfulness" or bool(row.get("facts"))


async def score_all(answers: list[dict], done: set[tuple[str, str]]) -> None:
    metrics = make_metrics()
    for row in answers:
        for name in METRICS:
            if (row["id"], name) in done or not metric_applicable(name, row):
                continue
            start = time.time()
            try:
                value = await score(metrics[name], name, row)
            except Exception as error:
                if judge_daily_limit(error):
                    raise QuotaReached from error
                print(f"score {row['id']} {name}: failed ({type(error).__name__})", flush=True)
                continue
            append_jsonl(RUNS_FILE, {"stage": "score", "id": row["id"], "metric": name, "value": value,
                                     "seconds": round(time.time() - start, 2)})
            print(f"score {row['id']} {name}: {value}", flush=True)


def summarize(answers: list[dict], scores: list[dict]) -> dict:
    by_case = defaultdict(dict)
    for s in scores:
        by_case[s["id"]][s["metric"]] = s["value"]
    rows = [{**a, **by_case.get(a["id"], {})} for a in answers]

    def block(subset: list[dict]) -> dict:
        summary = {"n": len(subset), "llm_written_rate": round(sum(r["written_by"] == "llm" for r in subset) / max(len(subset), 1), 3)}
        for name in METRICS:
            values = [r[name] for r in subset if r.get(name) is not None]
            if values:
                with_interval(summary, name, values)
                summary[f"{name}_n"] = len(values)
        return summary

    report = {"judge": JUDGE_MODEL, "generator": llm.MODEL, "embeddings": "BAAI/bge-m3",
              "finished": all(all(m in by_case.get(a["id"], {}) for m in METRICS) for a in answers)
              and len(answers) == 2 * CASES_PER_KIND,
              "overall": block(rows)}
    for key in ("kind", "lang"):
        groups = defaultdict(list)
        for r in rows:
            groups[r[key]].append(r)
        report[f"by_{key}"] = {name: block(sub) for name, sub in sorted(groups.items())}
    report["lowest"] = [{k: r.get(k) for k in ("id", "written_by", *METRICS)}
                        for r in sorted(rows, key=lambda r: r.get("faithfulness") if r.get("faithfulness") is not None else 2)[:5]]
    return report


def main() -> None:
    if "fresh" in sys.argv[1:] and RUNS_FILE.exists():
        RUNS_FILE.unlink()
    llm.use_backup = False
    llm.complete = watched_complete
    runs = read_jsonl(RUNS_FILE)
    answered = {r["id"] for r in runs if r["stage"] == "answer"}
    try:
        for case in build_cases():
            if case["id"] in answered:
                continue
            row = answer_case(case)
            append_jsonl(RUNS_FILE, row)
            print(f"answer {case['id']}: {row['intent']}, {row['written_by']}, {len(row['contexts'])} contexts", flush=True)
        runs = read_jsonl(RUNS_FILE)
        answers = [r for r in runs if r["stage"] == "answer"]
        done = {(r["id"], r["metric"]) for r in runs if r["stage"] == "score"}
        asyncio.run(score_all(answers, done))
    except QuotaReached:
        print("Groq daily quota reached: progress saved, run the same command later to resume.", flush=True)
    runs = read_jsonl(RUNS_FILE)
    report = summarize([r for r in runs if r["stage"] == "answer"], [r for r in runs if r["stage"] == "score"])
    REPORT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
