from urllib.parse import parse_qs, urlparse

from badil import schedule
from badil.api import replies


def test_three_times_a_day_for_a_week(monkeypatch):
    monkeypatch.setattr(schedule, "today", lambda: schedule.date(2026, 12, 15))
    plan = schedule.plan("Augmentin 1 g", times_per_day=3, duration_days=7)
    assert plan["times"] == ["08:00", "14:00", "20:00"] and plan["rrule"] == "RRULE:FREQ=DAILY;COUNT=7"
    query = parse_qs(urlparse(plan["events"][0]["google_url"]).query)
    assert query["dates"] == ["20261215T080000/20261215T081500"] and query["ctz"] == ["Africa/Tunis"]
    assert query["recur"] == ["RRULE:FREQ=DAILY;COUNT=7"] and query["text"] == ["Prendre Augmentin 1 g"]
    assert plan["ics"].count("BEGIN:VEVENT") == 3 and "DTSTART;TZID=Africa/Tunis:20261215T140000" in plan["ics"]


def test_ten_days_each_month_and_every_eight_hours(monkeypatch):
    monkeypatch.setattr(schedule, "today", lambda: schedule.date(2026, 12, 15))
    monthly = schedule.plan("Provera", times_per_day=1, days_per_month=10, start="2026-12-20")
    assert monthly["rrule"] == "RRULE:FREQ=MONTHLY;BYMONTHDAY=20,21,22,23,24,25,26,27,28,29"
    assert schedule.plan("X", every_hours=8)["times"] == ["00:00", "08:00", "16:00"]
    assert schedule.plan("X", times_per_day=5)["times"][-1] == "22:00"
    assert schedule.plan("X", times=["7:30", "bad", "21:00"])["times"] == ["07:30", "21:00"]
    assert schedule.plan("X", times_per_day=1, start="2020-01-01")["start"] == "2026-12-15"
    assert schedule.plan("X", times_per_day=1, start="demain")["start"] == "2026-12-16"


def test_never_guesses_a_rhythm():
    assert schedule.plan("Augmentin")["status"] == "need_rhythm"
    assert schedule.plan(None, times_per_day=2)["status"] == "need_medicine"
    assert "3 fois par jour" in replies.schedule_reply(schedule.plan("Augmentin"))


def test_service_entry_points_are_wired():
    from badil import service
    assert service.treatment_plan("Zyrtec", times_per_day=1)["status"] == "ready"
    assert service.nearest_pharmacies()["status"] == "need_location"
