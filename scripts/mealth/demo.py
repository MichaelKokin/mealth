"""Synthetic data to preview the page before any account is connected.

Every row says "demo" in its source and its via, and the page shows a banner, so it can never pass for a
measurement. It is written to data/demo.sqlite3, apart from the real store.
"""
from __future__ import annotations

import math
import random
from datetime import date, datetime, time, timedelta

from .timeutil import iso

VIA = {"en": "MEALTH demo data, not a measurement", "ru": "демо-данные MEALTH (demo), не измерение"}


def rows(tz, days: int = 42, today: date | None = None, language: str = "en", food: bool = True) -> list:
    """food=False leaves the diary out, for a person whose plan has none."""
    today = today or datetime.now(tz).date()
    rng = random.Random(7)
    out = []

    def add(metric, value, unit, day, source, moment=None, kind="measured", note=None):
        row = {"metric": metric, "value": value, "unit": unit, "day": day.isoformat(), "source": source + " (demo)",
               "via": VIA.get(language, VIA["en"]), "kind": kind}
        if moment:
            row["time"] = iso(datetime.combine(day, moment, tz))
        if note:
            row["note"] = note
        out.append(row)

    weight = 84.0
    for n in range(days, -1, -1):
        day = today - timedelta(days=n)
        weekend = day.weekday() >= 5
        sleep = 400 + rng.randint(-45, 50) + (25 if weekend else 0)
        add("sleep_minutes", sleep, "min", day, "Oura", time(7, rng.randint(0, 50)))
        add("sleep_score", min(96, 62 + (sleep - 360) // 5 + rng.randint(-4, 4)), "score", day, "Oura")
        add("readiness_score", 70 + rng.randint(-9, 14), "score", day, "Oura")
        add("hrv_night", 42 + rng.randint(-8, 9), "ms", day, "Oura", time(7, 5), note="Oura: average HRV during sleep")
        add("lowest_hr_night", 52 + rng.randint(-3, 4), "bpm", day, "Oura", time(7, 5))
        add("skin_temp_deviation", round(rng.uniform(-0.3, 0.35), 2), "°C", day, "Oura")
        steps = 6500 + rng.randint(-2500, 5200) + (2500 if weekend else 0)
        add("steps", steps if n else steps // 2, "steps", day, "Oura")
        add("total_kcal", 2350 + (steps - 7000) // 20 + rng.randint(-60, 60), "kcal", day, "Oura")
        weight -= 0.06 + rng.uniform(-0.02, 0.02)
        if rng.random() < 0.8:
            add("weight", round(weight + 0.4 * math.sin(n) + rng.uniform(-0.2, 0.2), 1), "kg", day,
                "Renpho", time(7, rng.randint(30, 59)))
            add("body_fat", round(23.5 - (days - n) * 0.03 + rng.uniform(-0.4, 0.4), 1), "%", day,
                "Renpho", time(7, rng.randint(30, 59)))
        if food and 0 < n <= 30:
            add("eaten_kcal", 1900 + rng.randint(-250, 300), "kcal", day, "Food diary", time(21, 30),
                kind="reported", note="final")
        if food and n == 0:  # today: a running total, not final yet
            add("eaten_kcal", 1240, "kcal", day, "Food diary", time(14, 30), kind="reported")
    return out
