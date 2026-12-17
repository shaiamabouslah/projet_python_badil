import asyncio
import importlib.util
import json
import math
import sys
import time
import types
from collections import defaultdict

from groq import RateLimitError
from openai import AsyncOpenAI

# ragas 0.4.3 imports a Vertex AI class that langchain-community 0.4 no longer ships. It is never used here.
VERTEX_MODULE = "langchain_community.chat_models.vertexai"
if importlib.util.find_spec(VERTEX_MODULE) is None:
    sys.modules[VERTEX_MODULE] = types.SimpleNamespace(ChatVertexAI=type("ChatVertexAI", (), {}))

from ragas.embeddings import BaseRagasEmbedding  # noqa: E402
from ragas.llms import llm_factory  # noqa: E402
from ragas.metrics.collections import AnswerRelevancy, ContextPrecisionWithoutReference, ContextRelevance, Faithfulness  # noqa: E402

from badil import llm  # noqa: E402
from badil.api import chat, writer  # noqa: E402
from badil.embedding.model import embed  # noqa: E402
from badil.evaluation.stats import with_interval  # noqa: E402
from badil.evaluation.tracking import log_run  # noqa: E402
from badil.jsonl import append_jsonl, read_jsonl  # noqa: E402
from badil.labels import short_name  # noqa: E402
from badil.paths import EVAL_DIR, MEDICINES_FILE  # noqa: E402

RUNS_FILE = EVAL_DIR / "ragas_runs.jsonl"
REPORT_FILE = EVAL_DIR / "ragas_report.json"
JUDGE_MODEL = "openai/gpt-oss-20b"
GROQ_URL = "https://api.groq.com/openai/v1"
JUDGE_RETRIES = 6
JUDGE_MAX_TOKENS = 4096
JUDGE_OPTIONS = {"openai/gpt-oss-20b": {"reasoning_effort": "low"}, "qwen/qwen3.8-27b": {"reasoning_effort": "none"}}
CASES_PER_KIND = 10
LANGUAGES = ("fr", "ar")
LEAFLET_QUESTIONS = (
    ("effets", "Quels sont les effets indésirables ?", "ما هي الآثار الجانبية؟"),
    ("prise", "Comment faut-il le prendre ?", "كيف يجب تناوله؟"),
    ("precautions", "Quelles précautions faut-il prendre ?", "ما هي الاحتياطات اللازمة؟"),
    ("contre_indications", "Qui ne doit pas le prendre ?", "من لا يجب أن يتناوله؟"),
    ("grossesse", "Peut-on le prendre pendant la grossesse ?", "هل يمكن تناوله أثناء الحمل؟"),
    ("allaitement", "Peut-on le prendre pendant l'allaitement ?", "هل يمكن تناوله أثناء الرضاعة؟"),
    ("interactions", "Peut-on le prendre avec d'autres médicaments ?", "هل يمكن تناوله مع أدوية أخرى؟"),
    ("oubli", "Que faire en cas d'oubli ?", "ماذا أفعل إذا نسيت جرعة؟"),
    ("surdose", "Que faire si j'en ai pris trop ?", "ماذا أفعل إذا تناولت أكثر من اللازم؟"),
    ("enfant", "Peut-on le donner à un enfant ?", "هل يمكن إعطاؤه لطفل؟"),
)
MINUTE_WAIT_SECONDS = 60
MAX_WAITS = 5
METRICS = ("faithfulness", "answer_relevancy", "context_precision", "context_relevance")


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
    questions = json.loads((EVAL_DIR / "leaflet_questions.json").read_text(encoding="utf-8"))
    keys = [key for key in dict.fromkeys(q["leaflet_key"] for q in questions) if key in brands]
    cases = []
    for i, ((topic, *texts), key) in enumerate(zip(LEAFLET_QUESTIONS[:CASES_PER_KIND], keys)):
        lang = LANGUAGES[i % 2]
        cases.append({"id": f"leaflet-general-{topic}-{lang}", "kind": "leaflet", "lang": lang,
                      "message": f"{brands[key]} : {texts[i % 2]}"})
    symptoms = json.loads((EVAL_DIR / "symptom_queries.json").read_text(encoding="utf-8"))
    for i, query in enumerate(symptoms[:CASES_PER_KIND]):
        lang = LANGUAGES[i % 2]
        cases.append({"id": f"symptom-{query['intent']}-{lang}", "kind": "symptom", "lang": lang,
                      "message": query["queries"][lang]})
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
            "context_precision": ContextPrecisionWithoutReference(llm=judge),
            "context_relevance": ContextRelevance(llm=judge)}


async def score(metric, name: str, row: dict) -> float | None:
    if name == "faithfulness":
        result = await metric.ascore(user_input=row["message"], response=row["response"], retrieved_contexts=[row["facts"]])
    elif name == "answer_relevancy":
        result = await metric.ascore(user_input=row["message"], response=row["response"])
    else:
        if not row["contexts"]:
            return None
        inputs = {"user_input": row["message"], "retrieved_contexts": row["contexts"]}
        if name == "context_precision":
            inputs["response"] = row["response"]
        result = await metric.ascore(**inputs)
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
              "finished": all(all(m in by_case.get(a["id"], {}) for m in METRICS if metric_applicable(m, a))
                              for a in answers)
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
    llm.get_client()  # stop now without a key, or template replies would be saved as answers
    llm.use_backup = False
    llm.complete = watched_complete
    runs = read_jsonl(RUNS_FILE)
    answered = {r["id"] for r in runs if r["stage"] == "answer"}
    cases = build_cases()
    ids = {case["id"] for case in cases}
    try:
        for case in cases:
            if case["id"] in answered:
                continue
            row = answer_case(case)
            append_jsonl(RUNS_FILE, row)
            print(f"answer {case['id']}: {row['intent']}, {row['written_by']}, {len(row['contexts'])} contexts", flush=True)
        runs = read_jsonl(RUNS_FILE)
        answers = [r for r in runs if r["stage"] == "answer" and r["id"] in ids]
        done = {(r["id"], r["metric"]) for r in runs if r["stage"] == "score"}
        asyncio.run(score_all(answers, done))
    except QuotaReached:
        print("Groq daily quota reached: progress saved, run the same command later to resume.", flush=True)
    runs = read_jsonl(RUNS_FILE)
    answers = [r for r in runs if r["stage"] == "answer" and r["id"] in ids]
    report = summarize(answers, [r for r in runs if r["stage"] == "score"])
    REPORT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if answers:
        print(f"logged to MLflow: run {log_run(report, answers, cases)}", flush=True)


if __name__ == "__main__":
    main()
