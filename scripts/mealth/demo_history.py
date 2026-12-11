"""Years of made-up weigh-ins and night pulse before the demo's recent days, so «Overview» has a history to draw.

Weight goes up slowly from 2019 to the start of the recent days and body fat with it; the night pulse comes from 2023.
Every row is labelled demo, like the rest; nobody real.
"""
from __future__ import annotations

import math
import random
from datetime import date, datetime, time, timedelta

from . import i18n
from .timeutil import iso

START, RECENT = 2750, 121  # days before today: the first weigh-in, and the first day demo.rows already covers


def rows(tz, today: date | None = None, language: str = "en") -> list:
    today = today or datetime.now(tz).date()
    rng = random.Random(23)
    out = []

    def add(metric, value, unit, day, source, moment):
        out.append({"metric": metric, "value": value, "unit": unit, "day": day.isoformat(), "source": source + " (demo)",
                    "via": i18n.say(language, "demo.via"), "kind": "measured", "time": iso(datetime.combine(day, moment, tz))})

    span = START - RECENT
    for n in range(START, RECENT, -1):
        day = today - timedelta(days=n)
        share = (START - n) / span  # 0 at the first weigh-in, 1 when the recent days begin
        if rng.random() < 0.3:  # two weigh-ins a week or so
            weight = 79.2 + 2.6 * share + 0.8 * math.sin(share * 9) * (1 - share) + rng.uniform(-0.5, 0.5)
            add("weight", round(weight, 1), "kg", day, "Renpho", time(7, rng.randint(30, 59)))
            add("body_fat", round(20.4 + 2.7 * share + rng.uniform(-0.5, 0.5), 1), "%", day, "Renpho", time(7, rng.randint(30, 59)))
        if n <= 1100 and rng.random() < 0.6:
            add("lowest_hr_night", round(57 - 4 * (1100 - n) / (1100 - RECENT) + rng.randint(-3, 3)), "bpm", day, "Oura", time(7, 5))
    return out
