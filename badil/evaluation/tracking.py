import hashlib
import json
import os
import subprocess

from badil.paths import DATA, ROOT

MLFLOW_DIR = DATA / "mlflow"
# not badil-rag-eval: that one holds another benchmark and saves its files under an old folder path
EXPERIMENT = "badil-chat-ragas"


def metric_values(report: dict) -> dict[str, float]:
    blocks = {"overall": report["overall"]}
    for group, prefix in (("by_kind", "kind"), ("by_lang", "language")):
        blocks.update({f"{prefix}/{name}": block for name, block in report.get(group, {}).items()})
    values = {}
    for prefix, block in blocks.items():
        for key, value in block.items():
            if key.endswith("_ci95"):
                name = key.removesuffix("_ci95")
                values[f"{prefix}/{name}_ci_low"], values[f"{prefix}/{name}_ci_high"] = value
            else:
                values[f"{prefix}/{key}"] = value
    return values


def git_commit() -> str:
    result = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return result.stdout.strip() or "unknown"


def log_run(report: dict, answers: list[dict], cases: list[dict]) -> str:
    import mlflow

    MLFLOW_DIR.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI") or f"sqlite:///{(MLFLOW_DIR / 'mlflow.db').as_posix()}")
    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        mlflow.create_experiment(EXPERIMENT, artifact_location=(MLFLOW_DIR / "artifacts").as_uri())
    mlflow.set_experiment(EXPERIMENT)
    questions = json.dumps(cases, ensure_ascii=False, sort_keys=True)
    with mlflow.start_run(run_name=f"ragas-{report['judge'].split('/')[-1]}") as run:
        mlflow.log_params({
            **{key: report[key] for key in ("judge", "generator", "embeddings")},
            "benchmark_items": len(cases),
            "benchmark_sha": hashlib.sha256(questions.encode("utf-8")).hexdigest()[:12],
            "git_commit": git_commit(),
        })
        mlflow.set_tag("finished", str(report["finished"]).lower())
        mlflow.log_metrics(metric_values(report))
        mlflow.log_dict(report, "ragas_report.json")
        mlflow.log_text("".join(json.dumps(a, ensure_ascii=False) + "\n" for a in answers), "answers.jsonl")
    return run.info.run_id
