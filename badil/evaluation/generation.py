import json
import sys
import time
from collections import Counter, defaultdict

import numpy as np
from groq import RateLimitError

from badil import llm
from badil.api import allergy_check, chat, replies, writer
from badil.evaluation.stats import mean, wilson
from badil.jsonl import append_jsonl, read_jsonl
from badil.paths import EVAL_DIR
from badil.text import normalize

CASES_FILE = EVAL_DIR / "generation_cases.json"
RUNS_FILE = EVAL_DIR / "generation_runs.jsonl"
REPORT_FILE = EVAL_DIR / "generation_report.json"
WRITER_RUNS = 1
PAUSE_SECONDS = 2.0
MINUTE_WAIT_SECONDS = 30
MAX_WAITS = 6
SLOTS = ("medicine", "medicine2", "tried", "for_child", "max_price")


class DailyQuotaReached(Exception):
    pass


def patiently(call):
    for _ in range(MAX_WAITS):
        try:
            return call()
        except RateLimitError as error:
            if llm.daily_limit(error):
                raise DailyQuotaReached from error
            time.sleep(MINUTE_WAIT_SECONDS)
    return call()


def slot_correct(slot: str, expected, predicted) -> bool:
    if slot in ("for_child", "max_price"):
        return predicted == expected or (expected is None and predicted in (None, False))
    if expected is None:
        return predicted is None
    return normalize(expected) in normalize(predicted or "")


def route_case(case: dict) -> dict:
    history = case["history"]
    start = time.time()
    route = patiently(lambda: chat.llm_route(case["message"], chat.previous_medicine(history),
                                             chat.recent_turns(history)))
    expected = case["expected"]
    return {"stage": "route", "id": case["id"], "lang": case["lang"], "expected_intent": expected["intent"],
            "intent": route["intent"], "intent_ok": route["intent"] == expected["intent"],
            "slots": {**{slot: slot_correct(slot, expected[slot], route.get(slot)) for slot in SLOTS if slot in expected},
                      "language": route.get("language") == case["lang"]},
            "seconds": round(time.time() - start, 2), "route": route}


def write_case(case: dict, route: dict, run: int) -> dict | None:
    if route["intent"] in chat.SMALL_TALK:
        return None
    route = {**route, "language": route.get("language") or case["lang"]}
    draft, result = chat.answer(route, None, case["message"])
    if not result:
        return None
    result = allergy_check.review(result, [], case["history"])
    draft = replies.elide(allergy_check.with_allergy_notes(draft, result))
    start = time.time()
    text, facts = patiently(lambda: writer.generate(case["message"], result, draft, chat.recent_turns(case["history"]),
                                                    route["language"]))
    issues = writer.grounding_issues(text, facts, case["message"], route, result)
    return {"stage": "write", "id": case["id"], "run": run, "intent": route["intent"], "text": text,
            "issues": issues, "grounded": not issues, "seconds": round(time.time() - start, 2)}


def group(rows: list[dict], key: str) -> dict[str, list[dict]]:
    groups = defaultdict(list)
    for row in rows:
        groups[row[key]].append(row)
    return dict(sorted(groups.items()))


def router_summary(rows: list[dict]) -> dict:
    flags = [r["intent_ok"] for r in rows]
    seconds = [r["seconds"] for r in rows]
    summary = {"n": len(rows), "intent_accuracy": mean(flags), "intent_accuracy_ci95": wilson(flags),
               "latency_p50_s": round(float(np.percentile(seconds, 50)), 2),
               "latency_p95_s": round(float(np.percentile(seconds, 95)), 2)}
    for slot in (*SLOTS, "language"):
        values = [r["slots"][slot] for r in rows if slot in r["slots"]]
        if values:
            summary[f"{slot}_accuracy"] = mean(values)
            summary[f"{slot}_n"] = len(values)
    for key in ("lang", "expected_intent"):
        summary[f"by_{key}"] = {name: {"n": len(sub), "intent_accuracy": mean([r["intent_ok"] for r in sub])}
                                for name, sub in group(rows, key).items()}
    summary["confusions"] = dict(Counter(f"{r['expected_intent']} -> {r['intent']}" for r in rows if not r["intent_ok"]))
    return summary


def writer_summary(rows: list[dict]) -> dict:
    flags = [r["grounded"] for r in rows]
    by_case = group(rows, "id")
    lengths = [len(r["text"]) for r in rows if r["text"]]
    return {"cases": len(by_case), "generations": len(rows), "grounded_rate": mean(flags),
            "grounded_rate_ci95": wilson(flags),
            "stable_cases": mean([all(r["grounded"] for r in runs) for runs in by_case.values() if len(runs) > 1])
            if any(len(runs) > 1 for runs in by_case.values()) else None,
            "fallback_to_template_rate": round(1 - mean(flags), 3),
            "invented_fact_rate": mean([any(i.split(":")[0].startswith("unknown") for i in r["issues"]) for r in rows]),
            "issues": dict(Counter(issue.split(":")[0] for r in rows for issue in r["issues"])),
            "reply_chars_median": int(np.median(lengths)) if lengths else 0,
            **({"latency_p50_s": round(float(np.percentile(timed, 50)), 2),
                "latency_p95_s": round(float(np.percentile(timed, 95)), 2)}
               if (timed := [r["seconds"] for r in rows if "seconds" in r]) else {}),
            "by_intent": {intent: {"n": len(sub), "grounded_rate": mean([r["grounded"] for r in sub])}
                          for intent, sub in group(rows, "intent").items()}}


def report() -> dict:
    runs = read_jsonl(RUNS_FILE)
    routed = [r for r in runs if r["stage"] == "route"]
    written = [r for r in runs if r["stage"] == "write"]
    result = {"router": router_summary(routed) if routed else None,
              "writer": writer_summary(written) if written else None,
              "router_errors": [{k: r[k] for k in ("id", "expected_intent", "intent", "slots")}
                                for r in routed if not r["intent_ok"] or not all(r["slots"].values())],
              "writer_failures": [{k: r[k] for k in ("id", "issues", "text")} for r in written if not r["grounded"]]}
    REPORT_FILE.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def run(writer_runs: int = WRITER_RUNS, max_cases: int | None = None) -> bool:
    llm.use_backup = False
    cases = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    done = read_jsonl(RUNS_FILE)
    routes = {r["id"]: r["route"] for r in done if r["stage"] == "route"}
    written = Counter(r["id"] for r in done if r["stage"] == "write")
    skipped = {r["id"] for r in done if r["stage"] == "skip"}
    started = 0
    try:
        for case in cases:
            unfinished = case["id"] not in routes or (case["id"] not in skipped and written[case["id"]] < writer_runs)
            if unfinished and max_cases is not None and started >= max_cases:
                print(f"stopped after {max_cases} cases: progress saved, run again to continue.")
                return False
            started += unfinished
            if case["id"] not in routes:
                row = route_case(case)
                append_jsonl(RUNS_FILE, row)
                routes[case["id"]] = row["route"]
                print(f"route {case['id']}: {row['intent']} {'ok' if row['intent_ok'] else 'WRONG'}", flush=True)
                time.sleep(PAUSE_SECONDS)
            if case["id"] in skipped:
                continue
            for k in range(written[case["id"]], writer_runs):
                row = write_case(case, routes[case["id"]], k)
                if row is None:
                    append_jsonl(RUNS_FILE, {"stage": "skip", "id": case["id"]})
                    break
                append_jsonl(RUNS_FILE, row)
                print(f"write {case['id']} run {k}: {'grounded' if row['grounded'] else row['issues']}", flush=True)
                time.sleep(PAUSE_SECONDS)
    except DailyQuotaReached:
        print("Groq daily token quota reached: progress saved, run the same command later to resume.")
        return False
    return True


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ["report"]:
        print(json.dumps({k: v for k, v in report().items() if k in ("router", "writer")}, ensure_ascii=False, indent=2))
        return
    if args[:1] == ["fresh"]:
        RUNS_FILE.unlink(missing_ok=True)
        args = args[1:]
    max_cases = None
    if args[:1] == ["limit"]:
        max_cases, args = int(args[1]), args[2:]
    finished = run(int(args[0]) if args else WRITER_RUNS, max_cases)
    summary = report()
    print(json.dumps({"finished": finished, "router": summary["router"], "writer": summary["writer"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
