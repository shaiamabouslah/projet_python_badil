import argparse
import asyncio
import json
import math
import os
import re
from collections import defaultdict

from dotenv import load_dotenv

from badil import llm
from badil.api import writer
from badil.embedding.chunks import LEAFLET_SECTIONS, SENTENCE_RE
from badil.embedding.model import embed
from badil.jsonl import read_jsonl
from badil.paths import EVAL_DIR, LEAFLETS_FILE, MEDICINES_FILE
from badil.retrieval import passages

QUESTIONS_FILE = EVAL_DIR / "leaflet_questions.json"
SAMPLES_FILE = EVAL_DIR / "ragas_leaflet_samples.json"
REPORT_FILE = EVAL_DIR / "ragas_leaflet_report.json"
DEFAULT_LIMIT = 20
TOP_K = 3
MAX_REFERENCE_CHARS = 2000
GROQ_OPENAI_BASE_URL = "https://api.groq.com/openai/v1"
LEAFLET_SCOPE = (
    "Notice officielle française (BDPM) pour le même principe actif et le même dosage ; "
    "vérifiez la notice de la boîte vendue en Tunisie."
)


def load_leaflets() -> dict[str, dict]:
    return {leaflet["key"]: leaflet for leaflet in read_jsonl(LEAFLETS_FILE)}


def medicines_by_leaflet() -> dict[str, dict]:
    medicines = {}
    for medicine in read_jsonl(MEDICINES_FILE):
        key = medicine.get("leaflet_key")
        if key and (key not in medicines or medicine["pct_code"] < medicines[key]["pct_code"]):
            medicines[key] = medicine
    return medicines


def leaflet_text(leaflet: dict) -> str:
    return " ".join(part for part in (leaflet.get(section) or "" for section in LEAFLET_SECTIONS) if part)


def reference_excerpt(leaflet: dict, pattern: str, max_chars: int = MAX_REFERENCE_CHARS) -> str:
    text = leaflet_text(leaflet)
    sentences = [sentence.strip() for sentence in SENTENCE_RE.split(text) if sentence.strip()]
    regex = re.compile(pattern, re.IGNORECASE)
    selected = []
    for index, sentence in enumerate(sentences):
        if regex.search(sentence):
            selected.extend(sentences[max(0, index - 1):min(len(sentences), index + 2)])
    excerpt = " ".join(dict.fromkeys(selected)) or text
    if len(excerpt) <= max_chars:
        return excerpt
    return excerpt[:max_chars].rsplit(" ", 1)[0]


def user_input_for(question: dict, brand_name: str) -> str:
    if question.get("language") == "ar":
        return f"{brand_name} : {question['question']}"
    return f"Concernant {brand_name} : {question['question']}"


def passage_section(passage: dict) -> str | None:
    sections = [source.get("section") for source in passage.get("sources", [])]
    return next((section for section in sections if section), None)


def build_sample(question: dict, index: int, medicine: dict, leaflet: dict, top_k: int) -> dict | None:
    found = passages.search_leaflet(question["leaflet_key"], question["question"], top_k=top_k)
    contexts = [result["text"] for result in found["results"]]
    if not contexts:
        return None
    brand_name = medicine["brand_name"]
    user_input = user_input_for(question, brand_name)
    result = {
        "status": "found",
        "medicine": brand_name,
        "question": question["question"],
        "passages": [{"section": passage_section(passage), "text": passage["text"]}
                     for passage in found["results"]],
        "scope": LEAFLET_SCOPE,
        "citations": [],
    }
    draft = f"Voici ce que dit la notice officielle de {brand_name} à ce sujet :"
    response, _ = writer.generate(user_input, result, draft, language=question.get("language") or "fr")
    return {
        "id": f"{index}:{question['leaflet_key']}:{question['language']}",
        "template": question.get("template"),
        "leaflet_key": question["leaflet_key"],
        "language": question.get("language") or "fr",
        "user_input": user_input,
        "response": response,
        "retrieved_contexts": contexts,
        "reference": reference_excerpt(leaflet, question["pattern"]),
    }


def selected_questions(limit: int) -> list[dict]:
    questions = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
    return questions if not limit else questions[:limit]


def question_total(limit: int) -> int:
    questions = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
    return len(questions) if not limit else min(limit, len(questions))


def build_samples(limit: int, top_k: int, start: int = 0, samples: list[dict] | None = None,
                  checkpoint=None) -> tuple[list[dict], int]:
    questions = selected_questions(limit)
    total = len(questions)
    samples = [] if samples is None else samples
    if start >= total:
        return samples, total
    leaflets = load_leaflets()
    medicines = medicines_by_leaflet()
    for position in range(start, total):
        question = questions[position]
        medicine = medicines.get(question["leaflet_key"])
        leaflet = leaflets.get(question["leaflet_key"])
        if medicine and leaflet:
            sample = build_sample(question, position, medicine, leaflet, top_k)
            if sample:
                samples.append(sample)
                print(f"sample {len(samples)}/{total}: {sample['id']}", flush=True)
        if checkpoint:
            checkpoint(samples, position + 1)
    return samples, total


def load_samples(limit: int, top_k: int, fresh: bool) -> list[dict]:
    cached_samples, processed = [], 0
    if not fresh and SAMPLES_FILE.exists():
        cached = json.loads(SAMPLES_FILE.read_text(encoding="utf-8"))
        if cached.get("top_k") == top_k:
            cached_samples = cached.get("samples", [])
            processed = cached.get("processed", len(cached_samples))
    total = question_total(limit)
    if limit and len(cached_samples) >= limit or not limit and processed >= total:
        return cached_samples[:limit] if limit else cached_samples

    def checkpoint(samples: list[dict], done: int) -> None:
        SAMPLES_FILE.write_text(json.dumps({"top_k": top_k, "processed": done, "samples": samples},
                                           ensure_ascii=False, indent=1), encoding="utf-8")

    samples, _ = build_samples(limit, top_k, start=min(processed, total), samples=cached_samples,
                               checkpoint=checkpoint)
    return samples[:limit] if limit else samples


def dataset_from_samples(samples: list[dict]):
    if not samples:
        raise ValueError("No RAGAS samples were generated")
    try:
        from ragas.dataset_schema import EvaluationDataset, SingleTurnSample
    except ImportError as error:
        raise RuntimeError("RAGAS is not installed. Run: pip install -r requirements.txt") from error
    fields = ("user_input", "response", "retrieved_contexts", "reference")
    return EvaluationDataset(samples=[SingleTurnSample(**{key: sample[key] for key in fields}) for sample in samples])


def ragas_llm():
    try:
        from openai import AsyncOpenAI
        from ragas.llms import llm_factory
    except ImportError as error:
        raise RuntimeError("RAGAS is not installed. Run: pip install -r requirements.txt") from error
    load_dotenv()
    client = AsyncOpenAI(api_key=os.environ["GROQ_API_KEY"], base_url=GROQ_OPENAI_BASE_URL,
                         timeout=llm.TIMEOUT_SECONDS, max_retries=llm.MAX_RETRIES)
    return llm_factory(llm.MODEL, provider="openai", client=client, temperature=0, max_tokens=2048)


def ragas_embeddings():
    try:
        from ragas.embeddings.base import BaseRagasEmbeddings
    except ImportError as error:
        raise RuntimeError("RAGAS is not installed. Run: pip install -r requirements.txt") from error

    class BadilEmbeddings(BaseRagasEmbeddings):
        def embed_query(self, text: str) -> list[float]:
            return embed([text])[0]

        def embed_documents(self, texts: list[str]) -> list[list[float]]:
            return embed(texts)

        async def aembed_query(self, text: str) -> list[float]:
            return await asyncio.to_thread(self.embed_query, text)

        async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
            return await asyncio.to_thread(self.embed_documents, texts)

    return BadilEmbeddings()


def ragas_metrics(include_answer_relevancy: bool = True) -> list:
    try:
        from ragas.metrics import AnswerRelevancy, ContextPrecision, ContextRecall, Faithfulness
    except ImportError as error:
        raise RuntimeError("RAGAS is not installed. Run: pip install -r requirements.txt") from error
    judge = ragas_llm()
    metrics = [Faithfulness(llm=judge), ContextPrecision(llm=judge), ContextRecall(llm=judge)]
    if include_answer_relevancy:
        metrics.append(AnswerRelevancy(llm=judge, embeddings=ragas_embeddings(), strictness=3))
    return metrics


async def evaluate_async(dataset, metrics: list):
    try:
        from ragas.evaluation import aevaluate
        from ragas.run_config import RunConfig
    except ImportError as error:
        raise RuntimeError("RAGAS is not installed. Run: pip install -r requirements.txt") from error
    run_config = RunConfig(timeout=llm.TIMEOUT_SECONDS * 3, max_workers=2)
    return await aevaluate(dataset, metrics=metrics, run_config=run_config, show_progress=True)


def finite_mean(values: list[float]) -> float | None:
    scores = [value for value in values if isinstance(value, (int, float)) and not math.isnan(value)]
    if not scores:
        return None
    return round(sum(scores) / len(scores), 4)


def summarize(result, samples: list[dict]) -> dict:
    metric_names = list(result.scores[0]) if result.scores else []
    report = {"n": len(samples), "metrics": {}, "by_language": {}, "samples": []}
    for metric in metric_names:
        report["metrics"][metric] = finite_mean([row[metric] for row in result.scores])
    languages = defaultdict(list)
    for sample, scores in zip(samples, result.scores):
        languages[sample.get("language") or "fr"].append(scores)
        report["samples"].append({
            "id": sample["id"], "template": sample.get("template"), "leaflet_key": sample["leaflet_key"],
            "language": sample.get("language") or "fr", "user_input": sample["user_input"],
            "response": sample["response"], "reference": sample["reference"],
            "retrieved_contexts": sample["retrieved_contexts"],
            "scores": {metric: round(value, 4) if isinstance(value, (int, float)) and not math.isnan(value) else None
                       for metric, value in scores.items()},
        })
    for language, rows in sorted(languages.items()):
        report["by_language"][language] = {"n": len(rows)}
        for metric in metric_names:
            report["by_language"][language][metric] = finite_mean([row[metric] for row in rows])
    return report


def run(limit: int, top_k: int, fresh: bool, include_answer_relevancy: bool) -> dict:
    if not limit:
        limit = len(json.loads(QUESTIONS_FILE.read_text(encoding="utf-8")))
    samples = load_samples(limit, top_k, fresh)
    dataset = dataset_from_samples(samples)
    metrics = ragas_metrics(include_answer_relevancy)
    result = asyncio.run(evaluate_async(dataset, metrics))
    report = summarize(result, samples)
    REPORT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Evaluate Badil leaflet answers with RAGAS.")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT,
                        help="number of leaflet questions to evaluate (0 means all)")
    parser.add_argument("--top-k", type=int, default=TOP_K, help="leaflet passages retrieved per question")
    parser.add_argument("--fresh", action="store_true", help="regenerate cached samples before evaluating")
    parser.add_argument("--skip-answer-relevancy", action="store_true",
                        help="skip answer_relevancy and its local embedding model")
    args = parser.parse_args(argv)
    report = run(args.limit, args.top_k, args.fresh, not args.skip_answer_relevancy)
    print(json.dumps({"report": str(REPORT_FILE), "n": report["n"], "metrics": report["metrics"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
