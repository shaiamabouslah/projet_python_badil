from datetime import datetime

from badil.evaluation import nightly


def test_stop_time_is_the_next_seven_oclock():
    assert nightly.stop_time(datetime(2026, 12, 12, 23, 30)) == datetime(2026, 12, 13, 7, 0)
    assert nightly.stop_time(datetime(2026, 12, 13, 1, 0)) == datetime(2026, 12, 13, 7, 0)


def test_nightly_skips_while_the_api_holds_the_store(monkeypatch, tmp_path):
    monkeypatch.setattr(nightly, "LOG_FILE", tmp_path / "nightly.log")
    monkeypatch.setattr(nightly, "api_running", lambda: True)
    monkeypatch.setattr(nightly, "run_step", lambda *args: (_ for _ in ()).throw(AssertionError("must not run")))
    nightly.main()
    assert "skipped" in (tmp_path / "nightly.log").read_text(encoding="utf-8")


def test_ragas_done_requires_a_finished_report(monkeypatch, tmp_path):
    from badil.evaluation import ragas_eval
    report = tmp_path / "ragas_report.json"
    monkeypatch.setattr(ragas_eval, "REPORT_FILE", report)
    assert nightly.ragas_done() is False
    report.write_text('{"finished": true}', encoding="utf-8")
    assert nightly.ragas_done() is True


def test_generation_cap_stops_and_resumes(monkeypatch, tmp_path):
    from badil import llm
    from badil.evaluation import generation
    monkeypatch.setattr(llm, "use_backup", True)
    cases = tmp_path / "cases.json"
    cases.write_text('[{"id": "a"}, {"id": "b"}, {"id": "c"}]', encoding="utf-8")
    monkeypatch.setattr(generation, "CASES_FILE", cases)
    monkeypatch.setattr(generation, "RUNS_FILE", tmp_path / "runs.jsonl")
    monkeypatch.setattr(generation, "PAUSE_SECONDS", 0)
    monkeypatch.setattr(generation, "route_case", lambda case: {"stage": "route", "id": case["id"], "intent": "x",
                                                                "intent_ok": True, "route": {}})
    monkeypatch.setattr(generation, "write_case", lambda case, route, k: {"stage": "write", "id": case["id"], "run": k,
                                                                          "grounded": True, "issues": []})
    assert generation.run(max_cases=2) is False
    assert generation.run(max_cases=2) is True
    rows = generation.read_jsonl(tmp_path / "runs.jsonl")
    assert [r["id"] for r in rows if r["stage"] == "route"] == ["a", "b", "c"]


def test_step_is_killed_when_the_wall_clock_passes_the_stop(monkeypatch, tmp_path):
    import time
    stop = datetime(2026, 12, 14, 7, 0)
    times = iter([datetime(2026, 12, 14, 6, 0)] + [datetime(2026, 12, 14, 11, 14)] * 10)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return next(times)

    monkeypatch.setattr(nightly, "datetime", Clock)
    monkeypatch.setattr(nightly, "LOG_FILE", tmp_path / "nightly.log")
    monkeypatch.setattr(nightly, "CHECK_SECONDS", 0.1)
    started = time.monotonic()
    with (tmp_path / "out.log").open("w") as output:
        nightly.run_step("slow", ["timeit", "-n", "1", "-r", "1", "import time; time.sleep(60)"], output, stop)
    assert time.monotonic() - started < 20
    assert "slow: stopped at 11:14" in (tmp_path / "nightly.log").read_text(encoding="utf-8")
