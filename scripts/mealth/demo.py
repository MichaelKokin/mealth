"""Synthetic data to preview the page before any account is connected.

Every row says "demo" in its source and its via, and the page shows a banner, so it can never pass for a
measurement. It is written to data/demo.sqlite3, apart from the real store.
"""
from __future__ import annotations

import math
import random
from datetime import date, datetime, time, timedelta

from . import i18n
from .timeutil import iso

# A made-up person for «About me»: nobody real, so the demo can show a name, an age and a figure.
PROFILE = {"name": "Alex Rowan", "born": "1990-03-14"}
# Their tape measurements in cm on three days (days before today); the waist and chest go down with the weight.
TAPE = {110: {"height": 178, "chest": 103.5, "waist": 88.5, "hips": 101, "neck": 39.5, "upper_arm": 33, "thigh": 58, "calf": 38.5,
              "foot_length": 27, "sleeve": 63.5, "inseam": 82, "shoulder_width": 44},
        60: {"chest": 102, "waist": 86, "hips": 100, "neck": 39, "upper_arm": 32.5, "thigh": 57.5, "calf": 38.5},
        12: {"chest": 101, "waist": 84, "hips": 99, "neck": 38.5, "upper_arm": 33, "thigh": 57, "calf": 38}}


# (sport, usual minutes, minutes per km or None)
WORKOUTS = (("running", 40, 5.6), ("cycling", 60, 2.4), ("strength_training", 45, None), ("walking", 50, 11.5), ("yoga", 35, None))


def rows(tz, days: int = 120, today: date | None = None, language: str = "en", food: bool = True) -> list:
    """food=False leaves the diary out, for a person whose plan has none. Readiness here leans on the night's sleep
    and the day before, so the readouts have something to find; it is still made up."""
    today = today or datetime.now(tz).date()
    rng = random.Random(7)
    out = []

    def add(metric, value, unit, day, source, moment=None, kind="measured", note=None, when=None):
        row = {"metric": metric, "value": value, "unit": unit, "day": day.isoformat(), "source": source + " (demo)",
               "via": i18n.say(language, "demo.via"), "kind": kind}
        if moment:
            row["time"] = iso(datetime.combine(day, moment, tz))
        if when:
            row["time"] = iso(when)
        if note:
            row["note"] = note
        out.append(row)

    extra = random.Random(13)  # its own stream: the stages and workouts leave every older demo number as it was
    weight = 81.6 + (days - 42) * 0.002  # nearly level: about 0.015 kg a week
    active_before = 420
    for n in range(days, -1, -1):
        day = today - timedelta(days=n)
        weekend = day.weekday() >= 5
        bedtime = round(23.1 + rng.uniform(-0.6, 1.9) + (0.5 if weekend else 0), 2)
        evening = day - timedelta(days=1)
        onset = datetime.combine(evening if bedtime < 24 else day, time(int(bedtime) % 24, int(bedtime % 1 * 60)), tz)
        sleep = round(415 - (bedtime - 23.5) * 45 + rng.randint(-40, 40) + (25 if weekend else 0))
        readiness = round(73 + (sleep - 410) * 0.07 - (active_before - 420) * 0.012 + rng.randint(-7, 7))
        add("bedtime", bedtime, "clock", day, "Oura", when=onset)
        add("sleep_minutes", sleep, "min", day, "Oura", time(7, rng.randint(0, 50)))
        add("sleep_score", min(96, 62 + (sleep - 360) // 5 + rng.randint(-4, 4)), "score", day, "Oura")
        deep, rem, awake = round(sleep * extra.uniform(0.14, 0.22)), round(sleep * extra.uniform(0.19, 0.26)), extra.randint(18, 55)
        for metric, value in (("sleep_deep", deep), ("sleep_rem", rem), ("sleep_light", sleep - deep - rem), ("sleep_awake", awake),
                              ("sleep_efficiency", round(sleep / (sleep + awake) * 100))):
            add(metric, value, "%" if metric == "sleep_efficiency" else "min", day, "Oura", time(7, 5))
        # About three workouts a week, at their end, the way a source writes them (workouts.py puts them together).
        if n and extra.random() < (0.55 if weekend else 0.35):
            sport, minutes, pace = extra.choice(WORKOUTS)
            minutes += extra.randint(-10, 15)
            end = datetime.combine(day, time(extra.choice((8, 13, 18, 19)), extra.choice((0, 15, 30, 45))), tz)
            note = "Oura workout: " + sport
            add("workout_minutes", minutes, "min", day, "Oura", note=note, when=end)
            add("workout_kcal", round(minutes * extra.uniform(6.5, 9.5)), "kcal", day, "Oura", note=note, when=end)
            if pace:
                add("workout_km", round(minutes / pace, 2), "km", day, "Oura", note=note, when=end)
        add("readiness_score", max(35, min(97, readiness)), "score", day, "Oura")
        add("hrv_night", 42 + rng.randint(-8, 9) + (sleep - 410) // 25, "ms", day, "Oura", time(7, 5),
            note="Oura: average HRV during sleep")
        add("lowest_hr_night", 52 + rng.randint(-3, 4), "bpm", day, "Oura", time(7, 5))
        add("respiratory_rate", round(14.6 + rng.uniform(-0.6, 0.6), 1), "/min", day, "Oura", time(7, 5))
        add("skin_temp_deviation", round(rng.uniform(-0.3, 0.35), 2), "°C", day, "Oura")
        steps = 6500 + rng.randint(-2500, 5200) + (2500 if weekend else 0)
        active = 380 + (steps - 6500) // 14 + rng.randint(-60, 160)
        add("steps", steps if n else steps // 2, "steps", day, "Oura")
        add("active_kcal", active if n else active // 2, "kcal", day, "Oura")
        add("total_kcal", 2350 + (steps - 7000) // 20 + rng.randint(-60, 60), "kcal", day, "Oura")
        active_before = active
        weight -= 0.002 + rng.uniform(-0.01, 0.01)
        if rng.random() < 0.8:
            add("weight", round(weight + 0.4 * math.sin(n) + rng.uniform(-0.2, 0.2), 1), "kg", day,
                "Renpho", time(7, rng.randint(30, 59)))
            add("body_fat", round(23.2 - (42 - n) * 0.004 + rng.uniform(-0.4, 0.4), 1), "%", day,
                "Renpho", time(7, rng.randint(30, 59)))
        if food and 0 < n <= 30:
            add("eaten_kcal", 1900 + rng.randint(-250, 300), "kcal", day, "Food diary", time(21, 30),
                kind="reported", note="final")
        if food and n == 0:  # today: a running total, not final yet
            add("eaten_kcal", 1240, "kcal", day, "Food diary", time(14, 30), kind="reported")
        for metric, value in TAPE.get(n, {}).items():
            add(metric, value, "cm", day, "Tape measure", time(8, 10), kind="reported")
    return out


def journal(rows: list, today: date, days: int = 75) -> dict:
    """A made-up day journal to go with `rows`: about one day in five is never kept (unknown, not «no habit»), and a
    late dinner tends to come before a lower readiness, so the demo has one clear row to show. It is still made up."""
    rng = random.Random(11)
    score = {row["day"]: row["value"] for row in rows if row["metric"] == "readiness_score"}
    out = {}
    for n in range(days, 0, -1):
        day = today - timedelta(days=n)
        morning = score.get((day + timedelta(days=1)).isoformat())
        if n > 1 and rng.random() < 0.2:
            continue
        marks = [habit for habit, share in (("screen_in_bed", 0.35), ("late_caffeine", 0.2), ("nap", 0.15),
                                             ("alcohol", 0.12), ("sauna", 0.06), ("stress", 0.1)) if rng.random() < share]
        if n == 1 or (morning is not None and rng.random() < (0.75 if morning < 72 else 0.15)):
            marks.append("late_meal")
        out[day.isoformat()] = {"marks": marks, "none": not marks}
    return out
