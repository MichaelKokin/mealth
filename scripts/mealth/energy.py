"""Daily energy: what was eaten by the food diary, and what was spent by the energy balance formula.

Spent comes from the scale, not from a wristband. Over the last weeks the diary says how much was eaten on
average and the trend line through every weigh-in says how fast the body's stores changed, so

    spent per day = eaten per day − change of body stores per day.

A kilogram of body weight is not all fat. Its energy follows the Forbes rule from the scale's own fat mass F:
the fat share of a change is F / (F + 10.4 kg); fat tissue holds 9440 kcal per kg and lean tissue 1816
(Hall, 2008). The formula therefore also absorbs a steady error of the diary: if the diary counts every meal
10% low, the formula's spending is 10% low too, and the balance still agrees with the scale.

The formula gives one level for a 28-day window. A device's daily energy (Oura total calories, WHOOP finished
cycles, Garmin, Apple Watch active + resting) gives the shape between days: inside a window every device day is
scaled by the one factor that makes their average match that window's formula. A day takes the window that ends
about two weeks after it, so it sits near the middle; at either end of the diary the nearest window. Days before
the diary began keep only the device's own number. The uncertainty of the weight trend is a 95% range. A day
without a complete diary total has no balance.
"""
from __future__ import annotations

import math
from datetime import date, timedelta
from statistics import mean

from .food_log import is_final

FAT_KCAL_PER_KG = 9440
LEAN_KCAL_PER_KG = 1816
FORBES_KG = 10.4
WINDOW_DAYS = 28
MIN_FOOD_DAYS = 7
MIN_WEIGH_DAYS = 6
SETTLED_RANGE = 150  # kcal per day: a narrower 95% range no longer moves the picture
SETTLED_FOOD_DAYS = 21
# Two-sided 95% Student t quantiles; above 30 degrees of freedom 1.96 is close enough.
T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
       11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086,
       21: 2.080, 22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060, 26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042}


def trend(points: dict):
    """Least-squares slope per day and its standard error for {day: value}."""
    pairs = [(date.fromisoformat(day).toordinal(), value) for day, value in points.items()]
    if len(pairs) < 3:
        return None
    mx, my = mean(x for x, _ in pairs), mean(y for _, y in pairs)
    sxx = sum((x - mx) ** 2 for x, _ in pairs)
    if not sxx:
        return None
    slope = sum((x - mx) * (y - my) for x, y in pairs) / sxx
    residual = sum((y - (my + slope * (x - mx))) ** 2 for x, y in pairs) / (len(pairs) - 2)
    return slope, math.sqrt(residual / sxx)


def formula(eaten: dict, weights: dict, fat: dict, until: str) -> dict:
    """Spending over the last WINDOW_DAYS up to `until`, or why it can't be had yet.
    eaten: {day: {"kcal": n, "final": bool}}, weights: {day: kg}, fat: {day: %}."""
    first = (date.fromisoformat(until) - timedelta(days=WINDOW_DAYS - 1)).isoformat()
    food = {day: row["kcal"] for day, row in eaten.items() if first <= day <= until and row.get("final")}
    if len(food) < MIN_FOOD_DAYS:
        return {"ready": False, "food_days": len(food), "need_food_days": MIN_FOOD_DAYS}
    start, end = min(food), (date.fromisoformat(max(food)) + timedelta(days=1)).isoformat()
    # The morning weigh-in after the last day already reflects that day's food.
    span = {day: value for day, value in weights.items() if start <= day <= end}
    fit = trend(span) if len(span) >= MIN_WEIGH_DAYS else None
    masses = [span[day] * fat[day] / 100 for day in span if day in fat and 0 < fat[day] < 100]
    if fit is None or not masses:
        return {"ready": False, "food_days": len(food), "weigh_days": len(span), "need_weigh_days": MIN_WEIGH_DAYS,
                "fat": bool(masses)}
    slope, error = fit
    fat_mass = mean(masses)
    share = fat_mass / (fat_mass + FORBES_KG)
    per_kg = share * FAT_KCAL_PER_KG + (1 - share) * LEAN_KCAL_PER_KG
    # Rounded before adding up, so the numbers on the page add up exactly: eaten − stores = spent ± range.
    eaten_mean = round(mean(food.values()))
    stores = round(slope * per_kg)
    spent = eaten_mean - stores
    half = round(T95.get(len(span) - 2, 1.96) * error * per_kg)
    return {"ready": True, "until": until, "kcal": spent, "low": spent - half, "high": spent + half,
            "range": half, "eaten": eaten_mean, "stores": stores, "kg_per_week": round(slope * 7, 2),
            "kcal_per_kg": round(per_kg), "fat_share": round(share, 2), "fat_mass": round(fat_mass, 1),
            "food_days": len(food), "weigh_days": len(span), "from": start, "to": end,
            "settled": half <= SETTLED_RANGE and len(food) >= SETTLED_FOOD_DAYS}


def calibrate(window: dict, device: dict, eaten: dict):
    same = [device[day] for day, row in eaten.items()
            if day in device and window["from"] <= day < window["to"] and row.get("final")]
    if not same:
        return None
    window["device"] = round(mean(same))
    window["factor"] = round(window["kcal"] / mean(same), 3)
    return window["kcal"] / mean(same)


def energy_days(device: dict, eaten: dict, windows=(), workouts=None) -> dict:
    """One row per day with whatever is known; a balance only when both sides are known for the whole day.
    workouts: {day: kcal} of recorded workouts from the same device, scaled like its day and never above it."""
    windows = sorted(windows, key=lambda window: window["until"])
    factors = [(window["until"], calibrate(window, device, eaten)) for window in windows]
    begun = windows[0]["from"] if windows else None

    def factor(day):
        if not windows:
            return 1
        if day < begun:
            return None
        middle = (date.fromisoformat(day) + timedelta(days=WINDOW_DAYS // 2 - 1)).isoformat()
        earlier = [value for until, value in factors if until <= middle]
        return earlier[-1] if earlier else factors[0][1]

    rows = {}
    for day in sorted({*device, *eaten}):
        row = {}
        if day in eaten:
            row["eaten"] = round(eaten[day]["kcal"])
            row["food_final"] = bool(eaten[day].get("final"))
        if day in device:
            row["device"] = round(device[day])
            scale = factor(day)
            if scale:
                row["burned"] = round(device[day] * scale)
                if workouts and day in workouts:
                    row["workouts"] = min(round(workouts[day] * scale), row["burned"])
                if row.get("food_final"):
                    row["balance"] = row["eaten"] - row["burned"]
        rows[day] = row
    return rows


def _by_day(rows) -> dict:
    days = {}
    for row in rows:
        days.setdefault(row["day"], []).append(row["value"])
    return {day: mean(values) for day, values in days.items()}


def _main_source(rows, prefer=()) -> str | None:
    counts = {}
    for row in rows:
        counts[row["source"]] = counts.get(row["source"], 0) + 1
    for name in prefer:
        if name in counts:
            return name
    return max(counts, key=counts.get) if counts else None


def summary(store, config) -> dict:
    """Energy for the page, with the sources each side came from."""
    tz = config.tz
    food_rows = store.daily("eaten_kcal", prefer=config.prefer("eaten_kcal"))
    eaten = {row["day"]: {"kcal": row["value"], "final": is_final(row, tz), "source": row["source"]}
             for row in food_rows}
    weight_rows = [row for row in store.rows("weight") if row["kind"] == "measured"]
    scale = _main_source(weight_rows, config.prefer("weight"))
    weights = _by_day(row for row in weight_rows if row["source"] == scale)
    fat = _by_day(row for row in store.rows("body_fat") if row["source"] == scale)
    device_rows = store.rows("total_kcal")
    device_name = _main_source(device_rows, config.prefer("total_kcal"))
    device = {row["day"]: row["value"] for row in store.daily("total_kcal", prefer=[device_name] if device_name else [])
              if row["source"] == device_name}
    finals = sorted(day for day, row in eaten.items() if row["final"])
    windows = [formula(eaten, weights, fat, day) for day in finals]
    spent = windows[-1] if windows else {"ready": False, "food_days": 0, "need_food_days": MIN_FOOD_DAYS}
    # Workout energy only from the device that gave the day's total, so the part is measured like the whole.
    workouts = {}
    for row in store.rows("workout_kcal"):
        if row["source"] == device_name and "workout_kcal" not in config.hidden():
            workouts[row["day"]] = workouts.get(row["day"], 0) + row["value"]
    rows = energy_days(device, eaten, [window for window in windows if window["ready"]], workouts)
    return {"formula": spent, "days": rows,
            "sources": {"food": sorted({row["source"] for row in eaten.values()}), "scale": scale,
                        "device": device_name}}
