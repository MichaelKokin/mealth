"""Workouts: the rows one workout left in the store, put together again into one session.

A source writes each workout as several rows at the same moment, its end (workout_minutes, workout_kcal,
workout_hr_avg, workout_hr_max, workout_km, workout_strain), with the sport in the note ("WHOOP workout: running").
Rows of the same source, route and moment are one session. The same workout often arrives twice (WHOOP and, through
it, Apple Health): the page shows one source's sessions, the preferred one or else the one with the most, and names
the others, so a workout is never counted twice.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

FIELDS = {"workout_minutes": "minutes", "workout_kcal": "kcal", "workout_hr_avg": "hr_avg", "workout_hr_max": "hr_max",
          "workout_km": "km", "workout_strain": "strain"}
# Vendors name one sport differently; the page has words for these keys and shows any other name as it came.
ALIASES = {"traditional_strength_training": "strength", "functional_strength_training": "strength",
           "weightlifting": "strength", "strength_training": "strength", "high_intensity_interval_training": "hiit",
           "hiking_rucking": "hiking", "outdoor_walk": "walking", "walk": "walking", "run": "running",
           "outdoor_run": "running", "bike": "cycling", "biking": "cycling", "indoor_cycling": "cycling",
           "spinning": "cycling", "pool_swim": "swimming", "swim": "swimming"}


def sport_of(note: str | None) -> str | None:
    """"WHOOP workout: Functional-Fitness" → "functional_fitness"; no sport in the note → None."""
    if not note or ": " not in note:
        return None
    key = re.sub(r"[^a-z0-9]+", "_", note.split(": ", 1)[1].strip().lower()).strip("_")
    return ALIASES.get(key, key) or None


def sessions(rows) -> list:
    """Sessions from workout rows of any sources, oldest first."""
    found = {}
    for row in rows:
        field = FIELDS.get(row.get("metric"))
        if not field or not row.get("time"):
            continue
        key = (row["source"], row.get("route") or "", row["time"])
        session = found.setdefault(key, {"end": row["time"], "day": row["day"], "source": row["source"],
                                         "via": row.get("via"), "sport": None})
        session[field] = row["value"]
        session["sport"] = session["sport"] or sport_of(row.get("note"))
    return sorted(found.values(), key=lambda s: (s["end"], s["source"]))


def main_source(found: list, prefer=()) -> str | None:
    counts = {}
    for session in found:
        counts[session["source"]] = counts.get(session["source"], 0) + 1
    for name in prefer:
        for source in counts:
            if source.casefold() == name.casefold():
                return source
    return max(sorted(counts), key=counts.get) if counts else None


def totals(found: list) -> dict:
    """What a list of sessions adds up to; a sum is given only when every session has that number."""
    out = {"count": len(found), "days": len({s["day"] for s in found})}
    for field in ("minutes", "kcal", "km"):
        values = [s[field] for s in found if isinstance(s.get(field), (int, float))]
        if values and len(values) == len(found):
            out[field] = round(sum(values), 2 if field == "km" else 0)
    sports = {}
    for session in found:
        name = session.get("sport") or ""
        sports[name] = sports.get(name, 0) + 1
    out["sports"] = sorted(sports.items(), key=lambda item: (-item[1], item[0]))
    return out


def weekly(found: list, until: str, weeks: int = 12) -> list:
    """Workouts and minutes per week (Monday to Sunday) for the last `weeks` weeks up to `until`. Weeks before the
    first workout of this source are left out: nothing recorded there is unknown, not a week without training."""
    if not found:
        return []
    last = date.fromisoformat(until)
    monday = last - timedelta(days=last.weekday())
    first = date.fromisoformat(min(s["day"] for s in found))
    first_monday = first - timedelta(days=first.weekday())
    out = []
    for back in range(weeks - 1, -1, -1):
        start = monday - timedelta(weeks=back)
        if start < first_monday:
            continue
        end = start + timedelta(days=6)
        inside = [s for s in found if start.isoformat() <= s["day"] <= end.isoformat()]
        minutes = [s["minutes"] for s in inside if isinstance(s.get("minutes"), (int, float))]
        out.append({"week": start.isoformat(), "count": len(inside),
                    "minutes": round(sum(minutes)) if len(minutes) == len(inside) else None,
                    "open": end > last})
    return out


def summary(store, config, days: int = 30, today: date | None = None) -> dict:
    """Workouts for the page: the chosen source's sessions in the period, their totals and the weeks."""
    today = today or datetime.now(config.tz).date()
    hidden = config.hidden()
    since = (today - timedelta(days=max(days, 7 * 12) + 7)).isoformat()
    rows = [row for metric in FIELDS if metric not in hidden for row in store.rows(metric, since)]
    every = sessions(rows)
    source = main_source(every, config.prefer("workout_minutes"))
    own = [s for s in every if s["source"] == source]
    first = (today - timedelta(days=days - 1)).isoformat()
    period = [s for s in own if first <= s["day"] <= today.isoformat()]
    return {"source": source, "others": sorted({s["source"] for s in every} - {source}),
            "from": first, "until": today.isoformat(), "sessions": period[::-1], "totals": totals(period),
            "weeks": weekly(own, today.isoformat())}
