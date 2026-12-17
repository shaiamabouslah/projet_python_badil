import json
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta

from badil.crawl.awake import keep_awake
from badil.evaluation import generation, leaflets, ragas_eval
from badil.embedding.index import server_url
from badil.paths import EVAL_DIR, ROOT

API_PORT = 8010
CASES_PER_NIGHT = 20
STOP_HOUR = 7
LOG_FILE = EVAL_DIR / "nightly.log"
CHECK_SECONDS = 30


def log(message: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M} {message}"
    print(line, flush=True)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def api_running() -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", API_PORT)) == 0


def stop_time(now: datetime) -> datetime:
    stop = now.replace(hour=STOP_HOUR, minute=0, second=0, microsecond=0)
    return stop if now < stop else stop + timedelta(days=1)


def generation_done() -> bool:
    cases = json.loads(generation.CASES_FILE.read_text(encoding="utf-8"))
    runs = generation.read_jsonl(generation.RUNS_FILE) if generation.RUNS_FILE.exists() else []
    routed = {r["id"] for r in runs if r["stage"] == "route"}
    finished = {r["id"] for r in runs if r["stage"] in ("write", "skip")}
    return all(c["id"] in routed and c["id"] in finished for c in cases)


def leaflets_done() -> bool:
    return leaflets.REPORT_FILE.exists() and "mcnemar_dense_hit1_vs_kept" in json.loads(
        leaflets.REPORT_FILE.read_text(encoding="utf-8"))


def ragas_done() -> bool:
    return ragas_eval.REPORT_FILE.exists() and json.loads(
        ragas_eval.REPORT_FILE.read_text(encoding="utf-8")).get("finished") is True


def run_step(name: str, args: list[str], output, stop: datetime) -> None:
    if (stop - datetime.now()).total_seconds() < 60:
        log(f"{name}: no time left before {STOP_HOUR}:00")
        return
    log(f"{name}: started")
    process = subprocess.Popen([sys.executable, "-m", *args], cwd=ROOT, stdout=output, stderr=subprocess.STDOUT)
    while process.poll() is None:
        if datetime.now() >= stop:
            process.kill()
            process.wait()
            log(f"{name}: stopped at {datetime.now():%H:%M}, progress saved")
            return
        time.sleep(CHECK_SECONDS)
    log(f"{name}: exit {process.returncode}")


def main() -> None:
    if api_running() and not server_url():
        log(f"skipped: the Badil API is running on port {API_PORT} and holds the local Qdrant store")
        return
    stop = stop_time(datetime.now())
    with keep_awake(), (EVAL_DIR / "nightly_output.log").open("a", encoding="utf-8") as output:
        if generation_done():
            log("generation: already finished")
        else:
            run_step("generation", ["badil.evaluation.generation", "limit", str(CASES_PER_NIGHT)], output, stop)
        if leaflets_done():
            log("leaflets: already finished")
        else:
            run_step("leaflets", ["badil.evaluation.leaflets"], output, stop)
        if ragas_done():
            log("ragas: already finished")
        else:
            run_step("ragas", ["badil.evaluation.ragas_eval"], output, stop)
    if generation_done() and leaflets_done() and ragas_done():
        log("all evaluations finished; the scheduled task can be removed")


if __name__ == "__main__":
    main()
