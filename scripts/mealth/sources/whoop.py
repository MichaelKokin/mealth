"""WHOOP through the official WHOOP Developer API v2.

Day rules (from a dashboard that ran on this for months): recovery and sleep belong to the day you woke up; a
cycle (sleep to sleep) belongs to the day its night ended, and its energy counts only when the cycle is finished
and scored. Steps come with the cycle too (step_count, in the API since 23 September 2026): they run from waking to
the next sleep, not midnight to midnight, and a running cycle's count is still growing ("day not over").
The API gives summaries, not continuous heart rate; for live pulse use the Bluetooth receiver.
"""
from __future__ import annotations

import math
import time
from datetime import date, timedelta
from urllib.parse import urlencode

from ..http import request
from ..timeutil import iso, parse_time

API = "https://api.prod.whoop.com/developer/v2/"
VIA = "WHOOP API v2"
SOURCE = "WHOOP"
KJ_PER_KCAL = 4.184
PROVIDER = {
    "name": "whoop", "label": "WHOOP",
    "authorize_url": "https://api.prod.whoop.com/oauth/oauth2/auth",
    "token_url": "https://api.prod.whoop.com/oauth/oauth2/token",
    "scopes": "read:recovery read:sleep read:cycles read:workout read:body_measurement offline",
    "refresh_extra": {"scope": "offline"},
}
COLLECTIONS = {"recovery": "recovery", "sleep": "activity/sleep", "cycles": "cycle", "workouts": "activity/workout"}


def fetch(endpoint: str, token: str, start: str, end: str, get=request, pause=0.0) -> list:
    params = {"limit": 25, "start": start, "end": end}
    rows, seen = [], set()
    while True:
        page = get(API + endpoint + "?" + urlencode(params), bearer=token)
        rows.extend(page.get("records") or [])
        cursor = page.get("next_token")
        if not cursor:
            return rows
        if cursor in seen:
            raise ValueError("WHOOP pagination repeated a cursor")
        seen.add(cursor)
        params["nextToken"] = cursor
        if pause:
            time.sleep(pause)


def _number(value):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def observations(raw: dict, tz) -> list:
    def day_of(stamp):
        return parse_time(stamp).astimezone(tz).date().isoformat()

    out = []

    def add(metric, value, unit, day, moment=None, note=None):
        if _number(value):
            row = {"metric": metric, "value": value, "unit": unit, "day": day, "source": SOURCE, "via": VIA,
                   "kind": "measured"}
            if moment:
                row["time"] = iso(parse_time(moment))
            if note:
                row["note"] = note
            out.append(row)

    sleeps = {row["id"]: row for row in raw.get("sleep", [])}
    nights = {row.get("cycle_id"): row for row in raw.get("sleep", []) if not row.get("nap") and row.get("end")}
    for row in raw.get("recovery", []):
        if row.get("score_state") not in (None, "SCORED"):
            continue
        woke = sleeps.get(row.get("sleep_id"), {}).get("end") or row.get("created_at")
        day, score = day_of(woke), row.get("score") or {}
        add("recovery_score", score.get("recovery_score"), "%", day, woke)
        add("resting_hr", score.get("resting_heart_rate"), "bpm", day, woke)
        add("hrv_rmssd", score.get("hrv_rmssd_milli"), "ms", day, woke)
        add("spo2", score.get("spo2_percentage"), "%", day, woke)
        add("skin_temp", score.get("skin_temp_celsius"), "°C", day, woke)
    for row in nights.values():
        if row.get("score_state") not in (None, "SCORED"):
            continue
        day, score = day_of(row["end"]), row.get("score") or {}
        stages = score.get("stage_summary") or {}
        parts = [stages.get(f"total_{name}_time_milli") for name in ("light_sleep", "rem_sleep", "slow_wave_sleep")]
        if all(_number(part) for part in parts):
            add("sleep_minutes", round(sum(parts) / 60000), "min", day, row["end"])
        for metric, field in (("sleep_light", "light_sleep"), ("sleep_rem", "rem_sleep"), ("sleep_deep", "slow_wave_sleep"),
                              ("sleep_awake", "awake")):
            if _number(stages.get(f"total_{field}_time_milli")):
                add(metric, round(stages[f"total_{field}_time_milli"] / 60000), "min", day, row["end"])
        add("sleep_efficiency", score.get("sleep_efficiency_percentage"), "%", day, row["end"])
        add("respiratory_rate", score.get("respiratory_rate"), "/min", day, row["end"])
        add("sleep_performance", score.get("sleep_performance_percentage"), "%", day, row["end"])
        # WHOOP's sleep need for this night: baseline plus sleep debt and recent strain, minus recent naps.
        need = score.get("sleep_needed") or {}
        parts = [need.get(field) for field in ("baseline_milli", "need_from_sleep_debt_milli",
                                                "need_from_recent_strain_milli", "need_from_recent_nap_milli")]
        if all(_number(part) for part in parts):
            add("sleep_need", round(sum(parts) / 60000), "min", day, row["end"],
                "WHOOP: baseline + sleep debt + recent strain − recent naps")
        # Bedtime in hours on the local clock, after midnight 24+ (23:30 is 23.5, 00:30 is 24.5), so later is larger;
        # the row's time is the sleep onset itself.
        if row.get("start"):
            onset = parse_time(row["start"]).astimezone(tz)
            hour = onset.hour + onset.minute / 60
            add("bedtime", round(hour + 24 if hour < 12 else hour, 2), "clock", day, row["start"])
    for row in raw.get("cycles", []):
        score = row.get("score") or {}
        night = nights.get(row["id"], {}).get("end")
        if night:
            day = day_of(night)
        elif row.get("end"):
            start, end = parse_time(row["start"]), parse_time(row["end"])
            day = (start + (end - start) / 2).astimezone(tz).date().isoformat()
        else:
            # A running cycle before its night has ended: labelled by its start it would overwrite yesterday's final
            # strain. It gets its day once the night is scored.
            continue
        add("strain", score.get("strain"), "strain", day)
        add("steps", row.get("step_count"), "steps", day, None,
            "WHOOP: from waking to the next sleep" + ("" if row.get("end") else "; day not over"))
        if row.get("end") and row.get("score_state") == "SCORED" and _number(score.get("kilojoule")):
            add("total_kcal", round(score["kilojoule"] / KJ_PER_KCAL), "kcal", day, row["end"],
                "WHOOP: finished cycle, sleep to sleep")
    # Every scored workout with its strain, at its end; from strain 8 the readouts count it as training, not a walk.
    # Its other numbers go at the same moment with the same note, so workouts.py can put the session together again.
    for row in raw.get("workouts", []):
        if row.get("end") and row.get("score_state") in (None, "SCORED"):
            score, day = row.get("score") or {}, day_of(row["end"])
            note = "WHOOP workout" + (": " + str(row["sport_name"])[:60] if row.get("sport_name") else "")
            add("workout_strain", score.get("strain"), "strain", day, row["end"], note)
            if row.get("start"):
                minutes = (parse_time(row["end"]) - parse_time(row["start"])).total_seconds() / 60
                if 0 < minutes < 24 * 60:
                    add("workout_minutes", round(minutes), "min", day, row["end"], note)
            if _number(score.get("kilojoule")):
                add("workout_kcal", round(score["kilojoule"] / KJ_PER_KCAL), "kcal", day, row["end"], note)
            add("workout_hr_avg", score.get("average_heart_rate"), "bpm", day, row["end"], note)
            add("workout_hr_max", score.get("max_heart_rate"), "bpm", day, row["end"], note)
            if _number(score.get("distance_meter")) and score["distance_meter"] > 0:
                add("workout_km", round(score["distance_meter"] / 1000, 2), "km", day, row["end"], note)
    return out


def sync(store, config, token_for, days: int = 30, get=request) -> int:
    token = token_for(PROVIDER)
    end = date.today() + timedelta(days=1)
    start = end - timedelta(days=days + 1)
    raw = {name: fetch(path, token, start.isoformat() + "T00:00:00Z", end.isoformat() + "T00:00:00Z", get=get)
           for name, path in COLLECTIONS.items()}
    return store.add(observations(raw, config.tz))
