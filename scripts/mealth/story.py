"""The short story of the numbers: this week against the week before, and month by month since the start.

Only arithmetic on the person's own rows, one source per metric (the one shown on the charts), nothing judged:
a change is a change, not «better» or «worse». A week is the seven complete days before today; a total that grows
through the day (steps, calories) never counts today. A week needs four days with data on both sides, a month three,
and the month view needs three such months; otherwise the metric is left out rather than guessed.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from statistics import mean, median

from . import metrics

WEEK = ("sleep_minutes", "readiness_score", "recovery_score", "body_battery", "resting_hr", "lowest_hr_night",
        "hrv_rmssd", "hrv_night", "hrv_sdnn", "steps", "active_kcal", "eaten_kcal", "weight")
MONTHS = ("weight", "body_fat", "waist", "resting_hr", "lowest_hr_night", "hrv_rmssd", "hrv_night", "hrv_sdnn",
          "sleep_minutes", "steps")
WEEK_DAYS, MIN_WEEK_DAYS, MIN_MONTH_DAYS, MIN_MONTHS = 7, 4, 3, 3


def _source(rows) -> str | None:
    counts = {}
    for row in rows:
        counts[row["source"]] = counts.get(row["source"], 0) + 1
    return max(sorted(counts), key=counts.get) if counts else None


def week(daily: dict, today: str) -> list:
    """daily: {metric: [one row per day as store.daily gives it]}. Each metric's last seven complete days against the
    seven before, from the source that gave most of those fourteen days."""
    end = date.fromisoformat(today)
    now_from = (end - timedelta(days=WEEK_DAYS)).isoformat()
    before_from = (end - timedelta(days=2 * WEEK_DAYS)).isoformat()
    out = []
    for metric in WEEK:
        rows = [row for row in daily.get(metric, []) if before_from <= row["day"] < today
                and not str(row.get("note") or "").endswith("day not over")]
        source = _source(rows)
        rows = [row for row in rows if row["source"] == source]
        now = [row["value"] for row in rows if row["day"] >= now_from]
        before = [row["value"] for row in rows if row["day"] < now_from]
        if len(now) < MIN_WEEK_DAYS or len(before) < MIN_WEEK_DAYS:
            continue
        out.append({**metrics.describe(metric), "source": source, "now": round(mean(now), 2), "before": round(mean(before), 2),
                    "change": round(mean(now) - mean(before), 2), "days_now": len(now), "days_before": len(before),
                    "from": before_from, "split": now_from, "until": (end - timedelta(days=1)).isoformat()})
    return out


def months(daily: dict, today: str) -> list:
    """Each metric's median per calendar month, from its main source; the month still running is marked open."""
    current = today[:7]
    out = []
    for metric in MONTHS:
        rows = [row for row in daily.get(metric, []) if row["day"] < today or not metrics.describe(metric)["summed"]]
        source = _source(rows)
        by_month = {}
        for row in rows:
            if row["source"] == source:
                by_month.setdefault(row["day"][:7], []).append(row["value"])
        points = [{"month": month, "value": round(median(values), 2), "days": len(values), "open": month == current}
                  for month, values in sorted(by_month.items()) if len(values) >= MIN_MONTH_DAYS]
        if len(points) < MIN_MONTHS:
            continue
        out.append({**metrics.describe(metric), "source": source, "first": points[0], "last": points[-1], "points": points})
    return out


def summary(store, config, today: date | None = None) -> dict:
    today = today or datetime.now(config.tz).date()
    hidden = config.hidden()
    wanted = [metric for metric in dict.fromkeys(WEEK + MONTHS) if metric not in hidden]
    daily = {metric: store.daily(metric, prefer=config.prefer(metric), highest=config.highest(metric)) for metric in wanted}
    language = config.language
    named = lambda items: [{**item, "label": metrics.describe(item["metric"], language)["label"]} for item in items]
    return {"today": today.isoformat(), "week": named(week(daily, today.isoformat())),
            "months": named(months(daily, today.isoformat()))}


def day_values(rows: list, day: str, prefer_for=lambda metric: (), highest_for=lambda metric: False, hidden=()) -> list:
    """Every metric of one day, the shown reading of each with its source, beside the median of the 28 days before
    (once seven of them have data). Workouts stay with workouts.py: a day can hold several of them."""
    from .store import _pick
    first = (date.fromisoformat(day) - timedelta(days=28)).isoformat()
    by_metric = {}
    for row in rows:
        if first <= row["day"] <= day and row["metric"] not in hidden and not row["metric"].startswith("workout_"):
            by_metric.setdefault(row["metric"], {}).setdefault(row["day"], []).append(row)
    order = {metric: index for index, metric in enumerate(metrics.CATALOG)}
    out = []
    for metric, days in by_metric.items():
        if day not in days:
            continue
        shown = _pick(days[day], prefer_for(metric), highest_for(metric))
        before = [_pick(items, prefer_for(metric), highest_for(metric)) for key, items in days.items() if key < day]
        before = [row["value"] for row in before if row["source"] == shown["source"]]
        out.append({**metrics.describe(metric), "value": shown["value"], "source": shown["source"], "via": shown["via"],
                    "time": shown["time"], "note": shown["note"], "others": len(shown["others"]),
                    "usual": round(median(before), 2) if len(before) >= 7 else None, "usual_days": len(before)})
    groups = {group: index for index, group in enumerate(metrics.GROUPS)}
    return sorted(out, key=lambda item: (groups.get(item["group"], 99), order.get(item["metric"], 999)))


def day(store, config, day: str) -> dict:
    first = (date.fromisoformat(day) - timedelta(days=28)).isoformat()
    rows = [row for row in store.rows(since=first) if row["day"] <= day]
    hidden = config.hidden()
    found = day_values(rows, day, config.prefer, config.highest, hidden)
    from . import workouts
    sessions = workouts.sessions(row for row in rows if row["day"] == day and row["metric"] not in hidden)
    return {"day": day, "values": [{**item, "label": metrics.describe(item["metric"], config.language)["label"]}
                                   for item in found], "workouts": sessions}
