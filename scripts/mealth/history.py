"""«Overview» across the years: the numbers for «Health since YYYY», computed here from the same data the other pages use.

    kpis    → weight, body fat, the key lab tests the person has and the resting pulse: the first value (a yearly median
              for the body, the first result for a test), the last one, the change and a line of what came between
    lanes   → one row per topic of the medical record: its events by date and its lab results in or outside the range
    weight  → monthly medians of weight and body fat, yearly medians, and the record's findings and treatment as marks
    labs    → the key tests on one time scale, with the lab's range and how many results were outside it
    devices → the last year of resting pulse, HRV, sleep and steps, day by day with a 30-day average
    years   → per year: entries, test dates, weigh-ins and the median weight, and the year's events

Only arithmetic on the person's own rows; a change is a change, never «better» or «worse».
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from statistics import median

from . import labs, medical

KEY_LABS = ("ldl", "alt", "vitamin_d", "glucose", "hba1c", "tsh", "ferritin", "cholesterol", "creatinine", "hdl")
KPI_LABS, SMALL_LABS = 3, 6
PULSE = ("resting_hr", "lowest_hr_night")
HRV = ("hrv_rmssd", "hrv_night", "hrv_sdnn")
DEVICE_DAYS, AVERAGE_DAYS = 365, 30
OUT = ("high", "low", "marked", "differs")


def _daily(store, config, metric: str, since: str | None = None) -> list:
    return [row for row in store.daily(metric, since, prefer=config.prefer(metric), highest=config.highest(metric))
            if not str(row.get("note") or "").endswith("day not over")]


def monthly(rows: list) -> list:
    months = {}
    for row in rows:
        months.setdefault(row["day"][:7], []).append(row["value"])
    return [{"month": month, "v": round(median(values), 2), "n": len(values)} for month, values in sorted(months.items())]


def yearly(rows: list, minimum: int = 3) -> list:
    years = {}
    for row in rows:
        years.setdefault(int(row["day"][:4]), []).append(row["value"])
    return [{"year": year, "v": round(median(values), 2), "n": len(values)} for year, values in sorted(years.items()) if len(values) >= minimum]


def kpi(key: str, first: dict, last: dict, points: list, unit: str, **extra) -> dict:
    """The change from the first value to the last; the line between is what the card draws."""
    first, last = {**first, "v": round(first["v"], 2)}, {**last, "v": round(last["v"], 2)}
    return {"key": key, "unit": unit, "first": first, "last": last, "delta": round(last["v"] - first["v"], 2),
            "points": [{**p, "v": round(p["v"], 2)} for p in points], **extra}


def _series(results: list) -> dict:
    out = {}
    for row in results:
        if row.get("series") and not row["series"].startswith("name:") and isinstance(row.get("main"), (int, float)):
            out.setdefault(row["series"], []).append(row)
    for rows in out.values():
        rows.sort(key=lambda r: r["date"])
    return out


def build(store, config, demo: bool = False, today: date | None = None) -> dict:
    today = today or datetime.now(config.tz).date()
    record = medical.summary(config, demo, today)
    lab = labs.summary(config, demo)
    entries = record["entries"]
    weight = _daily(store, config, "weight") if store else []
    fat = _daily(store, config, "body_fat") if store else []
    first_days = [e["date"] for e in entries] + [r["date"] for r in lab["results"] if r.get("date")] + [w["day"] for w in weight]
    first_year = int(min(first_days)[:4]) if first_days else today.year
    kpis = []
    for key, rows, unit in (("weight", weight, "kg"), ("body_fat", fat, "%")):
        years = yearly(rows)
        if len(years) > 1:
            kpis.append(kpi(key, {"v": years[0]["v"], "year": years[0]["year"]}, {"v": rows[-1]["value"], "date": rows[-1]["day"]},
                            [{"date": f"{p['year']}-07-01", "v": p["v"]} for p in years], unit, basis="yearly"))
    series = _series(lab["results"])
    key_labs = [key for key in KEY_LABS if len(series.get(key, [])) >= 2]
    for key in key_labs[:KPI_LABS]:
        rows = series[key]
        kpis.append(kpi(key, {"v": rows[0]["main"], "year": int(rows[0]["date"][:4])}, {"v": rows[-1]["main"], "date": rows[-1]["date"]},
                        [{"date": r["date"], "v": r["main"], "out": r.get("status") in OUT} for r in rows], rows[-1].get("main_unit") or "",
                        flag=rows[-1].get("status") if rows[-1].get("status") in OUT else None, basis="lab"))
    for metric in PULSE:
        months = monthly(_daily(store, config, metric)) if store else []
        if len(months) > 1:
            kpis.append(kpi(metric, {"v": months[0]["v"], "month": months[0]["month"]}, {"v": months[-1]["v"], "month": months[-1]["month"]},
                            [{"date": m["month"] + "-15", "v": m["v"]} for m in months], "bpm", basis="monthly"))
            break
    lanes = []
    results_by_group = {}
    for row in lab["results"]:
        results_by_group.setdefault(row.get("group"), []).append(row)
    from .topics import TOPICS
    systems = {topic: groups for topic, groups, _ in TOPICS}
    for topic in record["topics"]:
        labs_here = [{"date": r["date"], "out": r.get("status") in OUT, "id": r["id"]}
                     for group in systems.get(topic["id"], ()) for r in results_by_group.get(group, []) if r.get("date")]
        lanes.append({"topic": topic["id"], "status": topic["status"], "events": topic["events"],
                      "labs": sorted(labs_here, key=lambda r: r["date"])})
    marks = [{"date": e["date"], "kind": e["event"], "title": e["title"], "entry": e["id"]} for e in entries if e["event"] in ("finding", "treatment")]
    small = []
    for key in key_labs[:SMALL_LABS]:
        rows = series[key]
        last = rows[-1]
        small.append({"key": key, "unit": last.get("main_unit") or "", "low": last.get("main_low"), "high": last.get("main_high"),
                      "points": [{"date": r["date"], "v": r["main"], "out": r.get("status") in OUT, "lab": r.get("lab")} for r in rows],
                      "outside": sum(1 for r in rows if r.get("status") in OUT), "count": len(rows), "since": int(rows[0]["date"][:4])})
    since = (today - timedelta(days=DEVICE_DAYS)).isoformat()
    devices = []
    if store:
        for key, choices in (("pulse", PULSE), ("hrv", HRV), ("sleep", ("sleep_minutes",)), ("steps", ("steps",))):
            for metric in choices:
                rows = _daily(store, config, metric, since)
                if len(rows) >= 7:
                    points = [{"date": r["day"], "v": r["value"]} for r in rows]
                    average = []
                    for n, point in enumerate(points):
                        start = (date.fromisoformat(point["date"]) - timedelta(days=AVERAGE_DAYS - 1)).isoformat()
                        window = [p["v"] for p in points[max(0, n - AVERAGE_DAYS):n + 1] if p["date"] >= start]
                        average.append({"date": point["date"], "v": round(sum(window) / len(window), 2)})
                    devices.append({"key": key, "metric": metric, "source": rows[-1]["source"], "points": points, "average": average,
                                    "from": rows[0]["day"]})
                    break
    years = []
    lab_dates = sorted({r["date"] for r in lab["results"] if r.get("date")})
    for year in range(today.year, first_year - 1, -1):
        prefix = str(year)
        here = [e for e in entries if e["date"].startswith(prefix)]
        dates = [d for d in lab_dates if d.startswith(prefix)]
        weights = [w["value"] for w in weight if w["day"].startswith(prefix)]
        if not (here or dates or weights):
            continue
        years.append({"year": year, "entries": len(here), "lab_dates": len(dates), "weigh_ins": len(weights),
                      "weight": round(median(weights), 1) if weights else None,
                      "events": [{"date": e["date"], "title": e["title"], "type": e["type"], "topic": e["topic"], "event": e["event"], "entry": e["id"]}
                                 for e in sorted(here, key=lambda e: e["date"])]})
    return {"first_year": first_year, "today": today.isoformat(),
            "counts": {"entries": len(entries), "lab_dates": len(lab_dates), "weigh_ins": len(weight)},
            "kpis": kpis, "lanes": lanes, "weight": {"weight": monthly(weight), "fat": monthly(fat), "years": yearly(weight, 1), "marks": marks},
            "labs": small, "devices": devices, "years": years}
