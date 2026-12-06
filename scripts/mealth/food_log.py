"""Daily food totals from any diary: a ChatGPT chat, a nutrition app, a notebook.

    python3 -m mealth food add --day 2026-12-05 --kcal 2100 --protein 120 --source "ChatGPT · food diary"

The diary is the source; the time is when that total was stated (defaults to now). For a day the latest stated
total wins. A day counts as complete ("final") when its total was stated or re-checked after the day ended in
your time zone, or when you say so with --final. Only complete days enter the energy balance.
"""
from __future__ import annotations

from datetime import date, datetime

from .timeutil import day_end, iso, parse_time, utc_now

LIMITS = {"kcal": ("eaten_kcal", "kcal", 15000), "protein": ("protein_g", "g", 1000), "fat": ("fat_g", "g", 1000),
          "fiber": ("fiber_g", "g", 500), "target": ("target_kcal", "kcal", 15000)}


def entries(day: str, values: dict, source: str, tz, reported_at: str | None = None, final: bool = False,
            now: datetime | None = None) -> list:
    now = now or utc_now()
    stated = parse_time(reported_at) if reported_at else now
    if (stated - now).total_seconds() > 300:
        raise ValueError("The total is stated in the future")
    if date.fromisoformat(day) > stated.astimezone(tz).date():
        raise ValueError("The diary day is later than the moment its total was stated")
    if values.get("kcal") is None:
        raise ValueError("Calories are required")
    complete = final or now >= day_end(day, tz)
    rows = []
    for key, value in values.items():
        if value is None:
            continue
        metric, unit, limit = LIMITS[key]
        if not 0 <= value <= limit:
            raise ValueError(f"Implausible {key}: {value}")
        rows.append({"metric": metric, "value": round(value, 1), "unit": unit, "day": day, "time": iso(stated),
                     "source": source, "via": "food diary", "kind": "reported", "fetched_at": iso(now),
                     "note": "final" if complete else "day not over"})
    return rows


def is_final(row: dict, tz) -> bool:
    if row.get("note") == "final":
        return True
    try:
        return parse_time(row["fetched_at"]) >= day_end(row["day"], tz)
    except (KeyError, ValueError):
        return False
