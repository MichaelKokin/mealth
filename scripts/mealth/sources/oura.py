"""Oura ring through the official Oura API v2 (checked against the OpenAPI 1.43 spec, December 2026).

OAuth2 only: personal access tokens were deprecated in December 2025. Every request needs a User-Agent.
A 403 means a missing scope or an expired Oura membership. Endpoint fields are in references/oura.md.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from urllib.parse import urlencode

from ..http import ApiError, request
from ..timeutil import iso, parse_time

API = "https://api.ouraring.com/v2/usercollection/"
VIA = "Oura API v2"
SOURCE = "Oura"
PROVIDER = {
    "name": "oura", "label": "Oura",
    "authorize_url": "https://cloud.ouraring.com/oauth/authorize",
    "token_url": "https://api.ouraring.com/oauth/token",
    "scopes": "daily heartrate spo2 workout",
    "pkce": True,
}
COLLECTIONS = ("daily_sleep", "sleep", "daily_readiness", "daily_activity", "daily_spo2", "workout")


def fetch(collection: str, token: str, start: str, end: str, get=request) -> list:
    """All documents of a collection between two days, following next_token."""
    params = {"start_date": start, "end_date": end}
    if collection == "heartrate":
        params = {"start_datetime": start, "end_datetime": end}
    rows, seen = [], set()
    while True:
        page = get(API + collection + "?" + urlencode(params), bearer=token)
        rows.extend(page.get("data") or [])
        cursor = page.get("next_token")
        if not cursor:
            return rows
        if cursor in seen:
            raise ValueError("Oura pagination repeated a cursor")
        seen.add(cursor)
        params["next_token"] = cursor


def _row(metric, value, unit, day, *, time=None, note=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    row = {"metric": metric, "value": value, "unit": unit, "day": day, "source": SOURCE, "via": VIA,
           "kind": "measured"}
    if time:
        row["time"] = time
    if note:
        row["note"] = note
    return row


def observations(raw: dict, tz) -> list:
    out = []
    for doc in raw.get("daily_sleep", []):
        out.append(_row("sleep_score", doc.get("score"), "score", doc["day"]))
    # Several sleep periods can share a day (naps). The main one is the long sleep; else the longest period.
    periods = {}
    for doc in raw.get("sleep", []):
        if doc.get("type") in ("deleted", "rest"):
            continue
        best = periods.get(doc["day"])
        key = (doc.get("type") == "long_sleep", doc.get("total_sleep_duration") or 0)
        if best is None or key > best[0]:
            periods[doc["day"]] = (key, doc)
    for day, (_, doc) in periods.items():
        end = doc.get("bedtime_end")
        seconds = doc.get("total_sleep_duration")
        if isinstance(seconds, (int, float)):
            out.append(_row("sleep_minutes", round(seconds / 60), "min", day, time=end))
        out.append(_row("hrv_night", doc.get("average_hrv"), "ms", day, time=end, note="Oura: average HRV during sleep"))
        out.append(_row("lowest_hr_night", doc.get("lowest_heart_rate"), "bpm", day, time=end))
        out.append(_row("hr_night_avg", doc.get("average_heart_rate"), "bpm", day, time=end))
        out.append(_row("respiratory_rate", doc.get("average_breath"), "/min", day, time=end))
        for metric, field in (("sleep_deep", "deep_sleep_duration"), ("sleep_rem", "rem_sleep_duration"),
                              ("sleep_light", "light_sleep_duration"), ("sleep_awake", "awake_time")):
            if isinstance(doc.get(field), (int, float)):
                out.append(_row(metric, round(doc[field] / 60), "min", day, time=end))
        out.append(_row("sleep_efficiency", doc.get("efficiency"), "%", day, time=end))
        if doc.get("bedtime_start"):  # hours on the local clock, after midnight 24+; the row's time is the onset
            onset = parse_time(doc["bedtime_start"])
            local = onset.astimezone(tz)
            hour = local.hour + local.minute / 60
            out.append(_row("bedtime", round(hour + 24 if hour < 12 else hour, 2), "clock", day, time=iso(onset)))
    for doc in raw.get("daily_readiness", []):
        out.append(_row("readiness_score", doc.get("score"), "score", doc["day"]))
        out.append(_row("skin_temp_deviation", doc.get("temperature_deviation"), "°C", doc["day"],
                        note="Oura: deviation from your baseline"))
    for doc in raw.get("daily_activity", []):
        out.append(_row("steps", doc.get("steps"), "steps", doc["day"]))
        out.append(_row("active_kcal", doc.get("active_calories"), "kcal", doc["day"]))
        out.append(_row("total_kcal", doc.get("total_calories"), "kcal", doc["day"]))
        out.append(_row("activity_score", doc.get("score"), "score", doc["day"]))
    for doc in raw.get("daily_spo2", []):
        average = (doc.get("spo2_percentage") or {}).get("average")
        out.append(_row("spo2", average, "%", doc["day"], note="Oura: average during sleep"))
    # Workouts at their end, with the activity in the note, so workouts.py can put each session together again.
    for doc in raw.get("workout", []):
        if not doc.get("end_datetime"):
            continue
        end = parse_time(doc["end_datetime"])
        day, note = end.astimezone(tz).date().isoformat(), "Oura workout" + (": " + str(doc["activity"])[:60] if doc.get("activity") else "")
        if doc.get("start_datetime"):
            minutes = (end - parse_time(doc["start_datetime"])).total_seconds() / 60
            if 0 < minutes < 24 * 60:
                out.append(_row("workout_minutes", round(minutes), "min", day, time=iso(end), note=note))
        out.append(_row("workout_kcal", doc.get("calories"), "kcal", day, time=iso(end), note=note))
        if isinstance(doc.get("distance"), (int, float)) and doc["distance"] > 0:
            out.append(_row("workout_km", round(doc["distance"] / 1000, 2), "km", day, time=iso(end), note=note))
    samples = [row for row in raw.get("heartrate", []) if isinstance(row.get("bpm"), (int, float))]
    if samples:
        last = max(samples, key=lambda row: row["timestamp"])
        moment = parse_time(last["timestamp"])
        out.append(_row("hr_latest", last["bpm"], "bpm", moment.astimezone(tz).date().isoformat(), time=iso(moment),
                        note="Oura sample: " + str(last.get("source", ""))))
    return [row for row in out if row]


def sync(store, config, token_for, days: int = 30, get=request) -> int:
    token = token_for(PROVIDER)
    end = date.today()
    start = end - timedelta(days=days)
    wanted = list(COLLECTIONS) + (["heartrate"] if config.source("oura").get("heartrate", True) else [])
    raw, refused = {}, []
    for name in wanted:
        if name == "heartrate":
            now = datetime.now(config.tz).replace(microsecond=0)
            span = (iso(now - timedelta(hours=6)), iso(now))
        else:
            # Oura files a night's sleep under the day you wake up; ask one day further to get last night.
            span = (start.isoformat(), (end + timedelta(days=1)).isoformat())
        try:
            raw[name] = fetch(name, token, *span, get=get)
        except ApiError as error:
            if error.status != 403:
                raise
            refused.append(name)  # this scope was not granted, or the membership has lapsed
    if refused and len(refused) == len(wanted):
        raise ApiError(403, "oura_refused_all: check the Oura membership and the granted scopes")
    if refused:
        print("Oura did not allow: " + ", ".join(refused) + " (scope not granted when connecting)")
    return store.add(observations(raw, config.tz))
