"""«Заряд», «Что сегодня отличается», «С чем связано восстановление»: three readouts on the morning score.

The morning score is the vendor's own: WHOOP recovery, Oura readiness or Garmin Body Battery. Apple Health has no
such score, so without one of these the readouts are not shown at all. Every input comes from the same source as
the score (the food diary aside), so one morning is never stitched together from two devices.

Every figure here is MEALTH's own calculation (kind `computed`) and names its inputs and dates. It compares a person
only with their own past days: ranks among recent days and differences between groups of days. A difference between
groups is an association, not a proven cause, and none of this is medical advice.

The day journal (journal.py) adds the person's own habits as factors: a habit marked on day D goes with morning D + 1,
and only days on which something was marked count.

Day labels: the score, sleep, sleep need, bedtime and the training before the night belong to the morning they end
on; the day's load (WHOOP strain, or active calories) belongs to its own day. So the day before morning D is D − 1,
and only days before today count as finished.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from statistics import mean, median, variance

from .energy import T95
from .journal import HABITS, marked
from .timeutil import parse_time

# The morning scores MEALTH knows. `bands` are the vendor's own published ranges, highest first; None means none
# were verified, and comparable days are then simply all days.
PROFILES = {
    "recovery_score": {  # WHOOP recovery zones: green 67–100, yellow 34–66, red 0–33
        "vendor": "WHOOP", "unit": "%", "bands": [(67, "green"), (34, "yellow"), (0, "red")],
        "load": "strain", "load_unit": "strain", "load_max": 21, "load_digits": 1,
        "hrv": "hrv_rmssd", "resting": "resting_hr", "temp": "skin_temp",
        "training": "workout_strain", "training_min": 8},  # a workout from WHOOP strain 8 is training, not a walk
    "readiness_score": {  # support.ouraring.com «Readiness Score»: 85–100, 70–84, 60–69, 0–59
        "vendor": "Oura", "unit": "", "bands": [(85, "optimal"), (70, "good"), (60, "fair"), (0, "attention")],
        "load": "active_kcal", "load_unit": "kcal", "load_max": None, "load_digits": 0,
        "hrv": "hrv_night", "resting": "lowest_hr_night", "temp": "skin_temp_deviation"},
    "body_battery": {  # Garmin's own ranges were not verified on an official page
        "vendor": "Garmin", "unit": "", "bands": None,
        "load": "active_kcal", "load_unit": "kcal", "load_max": None, "load_digits": 0,
        "hrv": "hrv_night", "resting": "resting_hr", "temp": None},
}

CHARGE_DAYS = 90              # comparable days come from the finished days of the last 90
MIN_DAYS = 10                 # fewer days than this and a typical value or a group is not shown
WHY_DAYS = 28                 # «что сегодня отличается» compares this morning with the four weeks before it
MIN_WHY_DAYS = 14
UNUSUAL = 0.75                # unusual: beyond at least three quarters of those days
SHOWN_FACTORS = 3
INFLUENCE_DAYS = 365          # calendar dates, today included
SHORT_SLEEP = 60              # minutes below the sleep need, or below the person's own median when there is no need
LATE_WORKOUT = 20             # a training ending at 20:00 or later
LATE_BED = 1                  # an hour or more later than the usual bedtime
HEAVY = 0.75                  # a heavy day: load not below the 75th percentile of the period
HISTORY_DAYS = INFLUENCE_DAYS + 2


def number(value):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def shift(day, days):
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def zone(score, bands):
    if not bands:
        return None
    for low, name in bands:
        if score >= low:
            return name
    return bands[-1][1]


def quantile(values, share):
    """Linear interpolation between the closest ranks, as in spreadsheets and numpy's default."""
    ordered = sorted(values)
    position = (len(ordered) - 1) * share
    low = math.floor(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def t95(df):
    """Two-sided 95% Student t quantile: the table at whole degrees of freedom rounded down (wider), above 30 the
    Cornish–Fisher expansion to the second order, within 0.0005 of the exact value."""
    if df <= 30:
        return T95[max(1, math.floor(df))]
    return 1.959964 + 2.3723 / df + 2.8226 / df ** 2


def _round(value, digits):
    return round(value, digits) if digits else round(value)


def _nice_top(value, step):
    return max(step, math.ceil(value / step) * step)


def charge(series, today, bands=None, load_max=None, digits=1):
    """The morning charge is the vendor's score, as measured. Today's load so far is placed among the final load of
    comparable days: the finished days of the last 90 whose morning fell in the same band, or all of them when fewer
    than ten match or the vendor has no bands. Nothing is subtracted from the charge: a share of a nonlinear score
    is not a reserve of strength."""
    score, load = series.get("score", {}), series.get("load", {})
    morning = score.get(today)
    if not number(morning):
        return {"ready": False, "day": today}
    first = shift(today, -CHARGE_DAYS)
    past = sorted((day, score[day], load[day]) for day in score
                  if first <= day < today and number(score[day]) and number(load.get(day)))
    here = zone(morning, bands)
    same = [row for row in past if here is not None and zone(row[1], bands) == here]
    used = same if len(same) >= MIN_DAYS else past
    now = load.get(today) if number(load.get(today)) else None
    result = {"ready": True, "day": today, "morning": round(morning), "zone": here,
              "load": None if now is None else _round(now, digits), "typical": None}
    if len(used) < MIN_DAYS:
        result["scale"] = load_max or (_nice_top(now * 1.15, 10 if digits else 100) if now else None)
        return result
    values = [row[2] for row in used]
    result.update(typical={key: _round(quantile(values, share), digits) for key, share in (("low", .25), ("mid", .5), ("high", .75))},
                  days=len(used), matched=used is same and here is not None, since=used[0][0], until=used[-1][0],
                  scale=load_max or _nice_top(max(values + [now or 0]) * 1.05, 10 if digits else 100))
    if now is not None:
        result["passed"] = sum(value < now for value in values)
    return result


def mornings(series):
    """Per morning, each value that may go with its score, keyed the way `why_today` and `influences` use it."""
    sleep, need = series.get("sleep", {}), series.get("sleep_need", {})
    load, trained = series.get("load", {}), series.get("training_before", {})
    bedtime = series.get("bedtime", {})
    first_workout = min(series.get("workouts", {}), default=None)
    has_need = bool(need)
    rows = {}
    for day in series.get("score", {}):
        before = shift(day, -1)
        row = {}
        for key in ("hrv", "resting", "respiratory_rate", "temp", "bedtime"):
            if number(series.get(key, {}).get(day)):
                row[key] = series[key][day]
        if has_need:  # the vendor says how much sleep was needed: compare with that
            if number(sleep.get(day)) and number(need.get(day)):
                row["sleep"], row["need"] = sleep[day], need[day]
                row["sleep_gap"] = sleep[day] - need[day]
        elif number(sleep.get(day)):  # no need from the vendor: the sleep itself, against the person's own nights
            row["sleep"] = sleep[day]
        if number(load.get(before)):
            row["load_before"] = load[before]
        # Known only once the source records workouts at all and the night itself is there: then no training
        # before it means there was none.
        if first_workout and before >= first_workout and number(bedtime.get(day)):
            row["training"] = trained[day] if number(trained.get(day)) else None
        rows[day] = row
    return rows


def rank(value, others):
    """How unusual a value is among others: whether it is lower or higher than most of them, and than how many."""
    higher_than = sum(other < value for other in others)
    lower_than = sum(other > value for other in others)
    return ("lower", lower_than) if lower_than >= higher_than else ("higher", higher_than)


WHY_KEYS = ("hrv", "resting", "sleep_gap", "sleep", "load_before", "bedtime", "respiratory_rate", "temp")


def why_today(series, today):
    """This morning's score and the inputs that were unusual against the four weeks before it; `compared` lists
    every input that had enough days to compare, so a missing one is never called usual."""
    score = series.get("score", {})
    value = score.get(today)
    if not number(value):
        return {"ready": False, "day": today}
    first = shift(today, -WHY_DAYS)
    days = sorted(day for day in score if first <= day < today and number(score[day]))
    if len(days) < MIN_WHY_DAYS:
        return {"ready": False, "day": today, "days": len(days), "need_days": MIN_WHY_DAYS}
    side, count = rank(value, [score[day] for day in days])
    rows = mornings(series)
    current = rows.get(today, {})
    factors, compared = [], []
    for key in WHY_KEYS:
        if key not in current or (key == "sleep" and "sleep_gap" in current):
            continue
        others = [rows[day][key] for day in days if key in rows[day]]
        if len(others) < MIN_WHY_DAYS:
            continue
        compared.append(key)
        factor_side, factor_count = rank(current[key], others)
        if factor_count / len(others) >= UNUSUAL:
            factor = {"key": key, "value": current[key], "side": factor_side, "count": factor_count, "of": len(others),
                      "day": shift(today, -1) if key == "load_before" else today}
            if key == "sleep_gap":
                factor.update(sleep=current["sleep"], need=current["need"])
            factors.append(factor)
    known = [rows[day]["training"] for day in days if "training" in rows[day]]
    if "training" in current and len(known) >= MIN_WHY_DAYS:
        compared.append("late_workout")
        late = current["training"]
        earlier = sum(other is not None and other >= LATE_WORKOUT for other in known)
        if late is not None and late >= LATE_WORKOUT and (len(known) - earlier) / len(known) >= UNUSUAL:
            factors.append({"key": "late_workout", "value": late, "side": "higher", "count": len(known) - earlier,
                            "of": len(known), "day": shift(today, -1)})
    factors.sort(key=lambda item: item["count"] / item["of"], reverse=True)
    return {"ready": True, "day": today, "score": round(value), "side": side, "count": count, "of": len(days),
            "median": round(median(score[day] for day in days)), "since": days[0], "until": days[-1],
            "factors": factors[:SHOWN_FACTORS], "unusual": len(factors), "compared": compared}


def compare(with_factor, without_factor):
    """Mean score with and without a factor and the Welch 95% interval of the difference.

    The verdict comes from the exact numbers. The page shows them rounded to one decimal, the difference as the
    difference of the rounded means so it adds up, and more decimals only when one would put a bound on the wrong
    side of zero.
    """
    result = {"with": {"days": len(with_factor)}, "without": {"days": len(without_factor)}}
    if min(len(with_factor), len(without_factor)) < MIN_DAYS:
        return {**result, "verdict": "few"}
    a, b = mean(with_factor), mean(without_factor)
    va, vb = variance(with_factor) / len(with_factor), variance(without_factor) / len(without_factor)
    se = math.sqrt(va + vb)
    diff = a - b
    if se:
        df = (va + vb) ** 2 / (va ** 2 / (len(with_factor) - 1) + vb ** 2 / (len(without_factor) - 1))
        half = t95(df) * se
    else:
        half = 0
    verdict = "lower" if diff + half < 0 else "higher" if diff - half > 0 else "unclear"
    for digits in (1, 2, 3):
        shown_a, shown_b = round(a, digits), round(b, digits)
        shown = round(shown_a - shown_b, digits)
        low, high = round(shown - round(half, digits), digits), round(shown + round(half, digits), digits)
        if verdict == ("lower" if high < 0 else "higher" if low > 0 else "unclear"):
            break
    result["with"]["mean"], result["without"]["mean"] = shown_a, shown_b
    return {**result, "diff": shown, "low": low, "high": high, "digits": digits, "verdict": verdict, "spread": bool(se)}


def influences(series, food, today, digits=1, journal_days=None):
    """The score on mornings after a factor against mornings without it, over the last 365 calendar dates.
    A factor the source cannot give at all is not tested; `skipped` says which and why.

    Habits come from the day journal and count only on kept days: a habit of day D goes with the morning of D + 1,
    and a habit nobody marked in the period is left out. `today` on a factor says whether this morning is one of the
    mornings after it (None: unknown). `journal_days`: mornings whose evening before was kept in the journal."""
    score = series.get("score", {})
    journal_days = journal_days or {}
    first = shift(today, -(INFLUENCE_DAYS - 1))
    days = sorted(day for day in score if first <= day <= today and number(score[day]))
    if not days:
        return {"since": None, "until": None, "days": 0, "factors": [], "journal_days": 0}
    rows = mornings(series)
    has_need = bool(series.get("sleep_need"))
    loads = [rows[day]["load_before"] for day in days if "load_before" in rows[day]]
    heavy_line = quantile(loads, HEAVY) if loads else None
    bedtimes = [rows[day]["bedtime"] for day in days if "bedtime" in rows[day]]
    usual_bed = median(bedtimes) if bedtimes else None
    sleeps = [rows[day]["sleep"] for day in days if "sleep" in rows[day]]
    usual_sleep = median(sleeps) if sleeps and not has_need else None
    basis = (food or {}).get("basis")

    def ate_over(day):
        meal = ((food or {}).get("days") or {}).get(shift(day, -1)) or {}
        if meal.get("food_final") and number(meal.get("eaten")) and number(meal.get("target")):
            return meal["eaten"] > meal["target"]
        return None

    def short(row, day):
        if has_need:
            return row["sleep_gap"] <= -SHORT_SLEEP if "sleep_gap" in row else None
        return row["sleep"] <= usual_sleep - SHORT_SLEEP if "sleep" in row and usual_sleep is not None else None

    tests = [
        ("short_sleep", short,
         {"minutes": SHORT_SLEEP, "basis": "need" if has_need else "median",
          **({} if has_need or usual_sleep is None else {"usual": round(usual_sleep)})}, bool(sleeps)),
        ("late_workout", lambda row, day: (row["training"] or 0) >= LATE_WORKOUT if "training" in row else None,
         {"hour": LATE_WORKOUT}, "workouts" in series),
        ("heavy_day", lambda row, day: row["load_before"] >= heavy_line if "load_before" in row else None,
         {"load": None if heavy_line is None else _round(heavy_line, digits)}, bool(loads)),
        ("late_bed", lambda row, day: row["bedtime"] >= usual_bed + LATE_BED if "bedtime" in row else None,
         {"usual": None if usual_bed is None else round(usual_bed, 2), "hours": LATE_BED}, bool(bedtimes)),
        ("ate_over", lambda row, day: ate_over(day), {"basis": basis}, bool(basis)),
    ] + [("habit", lambda row, day, key=key: marked(journal_days, shift(day, -1), key), {"habit": key}, True)
         for key in HABITS]
    results, skipped = [], []
    for key, test, rule, possible in tests:
        if not possible:
            skipped.append(key)
            continue
        groups = {True: [], False: []}
        for day in days:
            flag = test(rows[day], day)
            if flag is not None:
                groups[flag].append(score[day])
        if key == "habit" and not groups[True]:
            continue
        now = test(rows[today], today) if today in rows and number(score.get(today)) else None
        results.append({"key": key, "rule": rule, "today": now, **compare(groups[True], groups[False])})
    kept = sum(marked(journal_days, shift(day, -1), HABITS[0]) is not None for day in days)
    return {"since": days[0], "until": days[-1], "days": len(days), "factors": results, "skipped": skipped,
            "journal_days": kept}


# ——— From the store to the series ———

def _rows_of(store, metric, source, route, since):
    rows = [row for row in store.rows(metric, since) if row["source"] == source]
    same = [row for row in rows if row["route"] == route]
    return same or rows


def _by_day(rows):
    """The last reading of each day (by its time, then by when it was fetched)."""
    values, times = {}, {}
    for row in sorted(rows, key=lambda r: (r["time"] or "", r["fetched_at"] or "")):
        values[row["day"]], times[row["day"]] = row["value"], row["time"]
    return values, times


def training_before(bedtimes, workout_ends, tz):
    """Before each morning: the latest end of a training from noon of the day before to the start of that night's
    sleep, in hours on that evening's clock (21:10 is 21.17, half past midnight 24.5). Bound to the night itself,
    so neither a 04:00 cut nor a clock change moves it to another day."""
    ends = sorted(workout_ends)
    result = {}
    for morning, onset in bedtimes.items():
        evening = date.fromisoformat(morning) - timedelta(days=1)
        noon = datetime(evening.year, evening.month, evening.day, 12, tzinfo=tz)
        found = [end for end in ends if noon <= end <= onset]
        if found:
            local = found[-1].astimezone(tz)
            result[morning] = round(local.hour + local.minute / 60 + (24 if local.date() > evening else 0), 2)
    return result


def _pick_score(store, config):
    """The score of the most recent morning (WHOOP, then Oura, then Garmin on a tie) and its main source."""
    best = None
    hidden = config.hidden()
    for order, metric in enumerate(PROFILES):
        if metric in hidden:
            continue
        rows = store.rows(metric)
        if not rows:
            continue
        by_source = {}
        for row in rows:
            by_source.setdefault(row["source"], []).append(row)
        prefer = [name.casefold() for name in config.prefer(metric)]

        def place(name):
            return prefer.index(name.casefold()) if name.casefold() in prefer else len(prefer)

        source = min(by_source, key=lambda name: (place(name), -len(by_source[name]), name))
        last = max(by_source[source], key=lambda row: (row["day"], row["time"] or "", row["fetched_at"] or ""))
        key = (last["day"], -order)
        if best is None or key > best[0]:
            best = (key, metric, source, last)
    return best


def collect(store, config, today):
    """The series one morning score needs, all from the score's own source (and route when it has the metric)."""
    picked = _pick_score(store, config)
    if not picked:
        return None
    _, metric, source, last = picked
    profile = PROFILES[metric]
    route, since = last["route"], shift(today, -HISTORY_DAYS)
    hidden = config.hidden()
    inputs = {"score": metric, "load": profile["load"], "hrv": profile["hrv"], "resting": profile["resting"],
              "sleep": "sleep_minutes", "sleep_need": "sleep_need", "bedtime": "bedtime",
              "respiratory_rate": "respiratory_rate", "temp": profile["temp"]}
    series, used, times = {}, {}, {}
    for key, name in inputs.items():
        if not name or (name in hidden and key != "score"):
            continue
        values, stamps = _by_day(_rows_of(store, name, source, route, since))
        if values:
            series[key], used[key], times[key] = values, name, stamps
    training = profile.get("training")
    if training and training not in hidden and "bedtime" in series:
        workouts = _rows_of(store, training, source, route, since)
        if workouts:
            counts = {}
            for row in workouts:
                counts[row["day"]] = counts.get(row["day"], 0) + 1
            series["workouts"] = counts
            used["training"] = training
            onsets = {day: parse_time(stamp) for day, stamp in times["bedtime"].items() if stamp}
            ends = [parse_time(row["time"]) for row in workouts
                    if row["time"] and number(row["value"]) and row["value"] >= profile["training_min"]]
            series["training_before"] = training_before(onsets, ends, config.tz)
    return {"metric": metric, "source": source, "route": route, "via": last["via"], "profile": profile,
            "series": series, "inputs": used}


def _food(store, config, energy_days):
    """The day before each morning: was more eaten than the target the person set, or else than was spent by the
    energy balance? Only complete diary days count."""
    targets = sorted((row["day"], row["value"]) for row in store.rows("target_kcal"))
    basis = "target" if targets else "spent"
    days = {}
    for day, row in (energy_days or {}).items():
        if not row.get("food_final") or not number(row.get("eaten")):
            continue
        if basis == "target":
            earlier = [value for target_day, value in targets if target_day <= day]
            goal = earlier[-1] if earlier else None
        else:
            goal = row.get("burned")
        if number(goal):
            days[day] = {"eaten": row["eaten"], "target": goal, "food_final": True}
    return {"basis": basis if days else None, "days": days}


def summary(store, config, today, energy_days=None, journal_days=None):
    found = collect(store, config, today)
    if not found:
        return {"available": False, "day": today, "reason": "no_score"}
    profile, series = found["profile"], found["series"]
    food = _food(store, config, energy_days)
    digits = profile["load_digits"]
    result = {
        "available": True, "day": today, "kind": "computed",
        "score": {"metric": found["metric"], "source": found["source"], "via": found["via"], "route": found["route"],
                  "vendor": profile["vendor"], "unit": profile["unit"],
                  "bands": [[low, name] for low, name in profile["bands"]] if profile["bands"] else None},
        "load": {"metric": found["inputs"].get("load"), "unit": profile["load_unit"], "digits": digits},
        "inputs": found["inputs"], "has_need": bool(series.get("sleep_need")), "food_basis": food["basis"],
        "charge": charge(series, today, profile["bands"], profile["load_max"], digits),
        "why": why_today(series, today),
        "influences": influences(series, food, today, digits, journal_days),
    }
    skipped = result["influences"].get("skipped", [])
    result["skipped"] = [{"key": key, "reason": ("no_intensity" if key == "late_workout" and not profile.get("training")
                                                  else "no_data")} for key in skipped]
    return result
