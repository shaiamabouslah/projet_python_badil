import re
import urllib.parse
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TZ = "Africa/Tunis"
DEFAULT_TIMES = {1: ["08:00"], 2: ["08:00", "20:00"], 3: ["08:00", "14:00", "20:00"],
                 4: ["08:00", "12:00", "16:00", "20:00"]}
FIRST_DOSE_HOUR = 8
WAKING_HOURS = 14
MAX_PER_DAY = 6
MAX_DAYS = 365
DOSE_MINUTES = 15
RELATIVE_DAYS = {"aujourd'hui": 0, "today": 0, "demain": 1, "tomorrow": 1, "ghodwa": 1, "غدوة": 1, "غدا": 1,
                 "après-demain": 2, "apres-demain": 2, "apres demain": 2, "après demain": 2}
TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
GOOGLE_URL = "https://calendar.google.com/calendar/render?"


def today() -> date:
    return datetime.now(ZoneInfo(TZ)).date()


def whole(value, low: int, high: int) -> int | None:
    return int(value) if isinstance(value, (int, float)) and low <= value <= high else None


def dose_times(times_per_day=None, every_hours=None, times=None) -> list[str] | None:
    given = [f"{int(m.group(1)):02d}:{m.group(2)}" for t in times or [] if isinstance(t, str) and (m := TIME_RE.match(t.strip()))]
    if given:
        return sorted(set(given))[:MAX_PER_DAY]
    hours = whole(every_hours, 4, 24)
    if hours:
        return sorted(f"{(FIRST_DOSE_HOUR + i * hours) % 24:02d}:00" for i in range(24 // hours))
    count = whole(times_per_day, 1, MAX_PER_DAY)
    if count in DEFAULT_TIMES:
        return DEFAULT_TIMES[count]
    if count:
        return [f"{FIRST_DOSE_HOUR + round(i * WAKING_HOURS / (count - 1)):02d}:00" for i in range(count)]
    return None


def start_date(value) -> date:
    relative = RELATIVE_DAYS.get(" ".join(str(value or "").lower().split()))
    if relative is not None:
        return today() + timedelta(days=relative)
    try:
        chosen = date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        chosen = None
    return chosen if chosen and chosen >= today() else today()


def month_days(first: int, count: int) -> list[int]:
    return [(first - 1 + i) % 31 + 1 for i in range(count)]


def rule(start: date, duration_days: int | None, days_per_month: int | None) -> str:
    if days_per_month:
        days = ",".join(str(d) for d in month_days(start.day, days_per_month))
        return f"RRULE:FREQ=MONTHLY;BYMONTHDAY={days}"
    if duration_days:
        return f"RRULE:FREQ=DAILY;COUNT={duration_days}"
    return "RRULE:FREQ=DAILY"


def stamp(day: date, time: str, minutes: int = 0) -> str:
    moment = datetime.combine(day, datetime.strptime(time, "%H:%M").time()) + timedelta(minutes=minutes)
    return moment.strftime("%Y%m%dT%H%M%S")


def google_link(title: str, details: str, day: date, time: str, recurrence: str) -> str:
    query = {"action": "TEMPLATE", "text": title, "details": details, "ctz": TZ, "recur": recurrence,
             "dates": f"{stamp(day, time)}/{stamp(day, time, DOSE_MINUTES)}"}
    return GOOGLE_URL + urllib.parse.urlencode(query, quote_via=urllib.parse.quote)


def ics(title: str, details: str, day: date, times: list[str], recurrence: str) -> str:
    created = datetime.now(ZoneInfo("UTC")).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Badil//Rappels de traitement//FR", "CALSCALE:GREGORIAN"]
    for time in times:
        lines += ["BEGIN:VEVENT", f"UID:{stamp(day, time)}-{abs(hash((title, time)))}@badil", f"DTSTAMP:{created}",
                  f"DTSTART;TZID={TZ}:{stamp(day, time)}", f"DTEND;TZID={TZ}:{stamp(day, time, DOSE_MINUTES)}",
                  recurrence, f"SUMMARY:{title}", f"DESCRIPTION:{details}",
                  "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{title}", "TRIGGER:PT0M", "END:VALARM", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def describe(times: list[str], start: date, duration_days: int | None, days_per_month: int | None) -> str:
    hours = ", ".join(f"{int(t[:2])} h" + (t[3:] if t[3:] != "00" else "") for t in times)
    count = len(times)
    rhythm = f"{count} prise{'s' if count > 1 else ''} par jour ({hours})"
    if days_per_month:
        span = f"{days_per_month} jours par mois, à partir du {start:%d/%m/%Y}"
    elif duration_days:
        span = f"pendant {duration_days} jour{'s' if duration_days > 1 else ''}, à partir du {start:%d/%m/%Y}"
    else:
        span = f"tous les jours, à partir du {start:%d/%m/%Y}"
    return f"{rhythm}, {span}"


def plan(medicine: str | None, times_per_day=None, every_hours=None, duration_days=None, days_per_month=None,
         start=None, times=None) -> dict:
    if not medicine:
        return {"status": "need_medicine"}
    hours = dose_times(times_per_day, every_hours, times)
    if not hours:
        return {"status": "need_rhythm", "medicine": medicine}
    duration, monthly = whole(duration_days, 1, MAX_DAYS), whole(days_per_month, 1, 28)
    first = start_date(start)
    recurrence = rule(first, duration, monthly)
    title = f"Prendre {medicine}"
    summary = describe(hours, first, duration, monthly)
    details = f"Rappel créé avec Badil : {summary}. Suivez la posologie de votre ordonnance ou de votre pharmacien."
    return {"status": "ready", "medicine": medicine, "times": hours, "start": first.isoformat(),
            "duration_days": duration, "days_per_month": monthly, "summary": summary, "rrule": recurrence,
            "events": [{"time": t, "google_url": google_link(title, details, first, t, recurrence)} for t in hours],
            "ics": ics(title, details, first, hours, recurrence), "ics_name": f"badil-{first.isoformat()}.ics"}
