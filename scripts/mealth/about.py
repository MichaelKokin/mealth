"""Every number on «About me» with where it comes from, for «Where the numbers come from» and «Share».

Each item: {key, group, metric, value, unit, day, source, kind, medical, share}

    kind    → measured (a device measured it), reported (the person or a clinic wrote it down), estimate (a device's
              own estimate: body fat from a scale, calories, scores, sleep), calculated (counted here from other numbers)
    medical → health data a card shared by default must leave out
    share   → whether the share card starts with it: name, age, height, today's activity and sleep. Weight, body
              composition, tape measurements and anything medical start off; the person turns them on one by one.

«Today, live» counts heartbeats, breaths and blood pumped since midnight from the latest resting pulse and breathing
rate: an approximation, labelled «calculated», never a measurement.
"""
from __future__ import annotations

from datetime import datetime

from . import demo as demo_rows, labs, medical

BODY = ("height", "weight", "bmi", "body_fat")
TAPE = ("chest", "waist", "hips", "foot_length", "sleeve", "inseam", "shoulder_width", "neck", "upper_arm", "thigh", "calf")
LIVE = ("resting_hr", "steps", "active_kcal", "heartbeats", "breaths", "blood")
SLEEP = ("sleep_minutes", "sleep_score", "hrv")
ESTIMATES = {"body_fat", "fat_mass", "lean_mass", "muscle_mass", "bone_mass", "hydration", "active_kcal", "total_kcal",
             "sleep_minutes", "sleep_score", "readiness_score", "recovery_score", "body_battery", "sleep_deep", "sleep_rem"}
SHOWN_BY_DEFAULT = {"about.name", "about.age", "body.height", "live.resting_hr", "live.steps", "live.active_kcal",
                    "live.heartbeats", "live.breaths", "live.blood", "sleep.sleep_minutes", "sleep.sleep_score"}
MEDICAL = {"health.labs_outside", "health.conditions", "health.medicines", "body.bmi", "body.body_fat", "sleep.hrv"}
STROKE_LITRES = 0.07  # an average adult's blood per heartbeat at rest


def kind_of(row: dict) -> str:
    if row.get("kind") == "computed":
        return "calculated"
    if row.get("kind") in ("reported", "profile"):
        return "reported"
    return "estimate" if row["metric"] in ESTIMATES else "measured"


def item(group: str, key: str, row: dict | None = None, **values) -> dict:
    out = {"key": f"{group}.{key}", "group": group, "metric": key, "medical": f"{group}.{key}" in MEDICAL}
    if row:
        out.update(value=row["value"], unit=row.get("unit"), day=row["day"], source=row["source"], kind=kind_of(row))
    out.update(values)
    out["share"] = out["key"] in SHOWN_BY_DEFAULT and not out["medical"]
    return out


def numbers(store, config, demo: bool = False, now: datetime | None = None) -> list:
    now = now or datetime.now(config.tz)
    today = now.date().isoformat()
    latest = {row["metric"]: row for row in store.latest(config.prefer, config.highest)} if store else {}
    profile = demo_rows.PROFILE if demo else config.profile
    out = []
    if profile.get("name"):
        out.append(item("about", "name", value=profile["name"], kind="reported", source="profile", source_key="profile"))
    if profile.get("born"):
        out.append(item("about", "age", value=profile["born"], kind="reported", source="profile", source_key="profile"))
    for key in BODY:
        row = latest.get(key)
        if row:
            out.append(item("body", key, row))
        elif key == "bmi" and latest.get("height") and latest.get("weight"):
            h, w = latest["height"], latest["weight"]
            out.append(item("body", "bmi", value=round(w["value"] / (h["value"] / 100) ** 2, 1), unit="kg/m²",
                            day=max(h["day"], w["day"]), source="height and weight", source_key="height_weight", kind="calculated"))
    for key in TAPE:
        if latest.get(key):
            out.append(item("tape", key, latest[key]))
    resting = latest.get("resting_hr") or latest.get("lowest_hr_night")
    fresh = lambda row: bool(row) and row["day"] >= _days_ago(now, 1)
    if resting:
        out.append(item("live", "resting_hr", resting, metric=resting["metric"]))
    for key in ("steps", "active_kcal"):
        if fresh(latest.get(key)):
            out.append(item("live", key, latest[key]))
    minutes = now.hour * 60 + now.minute
    if resting and minutes:
        beats = resting["value"] * minutes
        out.append(item("live", "heartbeats", value=round(beats), unit="beats", day=today, kind="calculated",
                        source="resting pulse × minutes since midnight", source_key="heartbeats", inputs=[resting["metric"]]))
        out.append(item("live", "blood", value=round(beats * STROKE_LITRES), unit="L", day=today, kind="calculated",
                        source="heartbeats × 70 ml", source_key="blood", inputs=[resting["metric"]]))
    breathing = latest.get("respiratory_rate")
    if breathing and minutes:
        out.append(item("live", "breaths", value=round(breathing["value"] * minutes), unit="breaths", day=today, kind="calculated",
                        source="breathing rate × minutes since midnight", source_key="breaths", inputs=["respiratory_rate"]))
    for key in ("sleep_minutes", "sleep_score"):
        if latest.get(key):
            out.append(item("sleep", key, latest[key]))
    hrv = latest.get("hrv_rmssd") or latest.get("hrv_night")
    if hrv:
        out.append(item("sleep", "hrv", hrv, metric=hrv["metric"]))
    lab = labs.summary(config, demo)
    if lab["days"]:
        newest = lab["days"][0]
        outside = sum(1 for r in lab["results"] if r.get("date") == newest["date"] and r.get("status") in ("high", "low"))
        out.append(item("health", "labs_outside", value=outside, day=newest["date"], source="labs", source_key="labs", kind="measured"))
    record = medical.summary(config, demo)
    if record["conditions"]:
        out.append(item("health", "conditions", value=len(record["conditions"]), day=None, source="medical record", source_key="medical", kind="reported"))
    if record["medicines"]:
        out.append(item("health", "medicines", value=len(record["medicines"]), day=None, source="medical record", source_key="medical", kind="reported"))
    return out


def _days_ago(now: datetime, days: int) -> str:
    from datetime import timedelta
    return (now.date() - timedelta(days=days)).isoformat()


def share_choice(items: list, chosen: dict | None = None) -> list:
    """The keys the share card shows: the person's own switches, else the defaults. A calculated number shows only
    when what it is counted from shows too."""
    chosen = chosen or {}
    on = {i["key"] for i in items if (chosen.get(i["key"]) if isinstance(chosen.get(i["key"]), bool) else i["share"])}
    keep = []
    for i in items:
        if i["key"] not in on:
            continue
        needs = ["live.resting_hr"] if i["key"] in ("live.heartbeats", "live.blood") else []
        if any(n not in on for n in needs):
            continue
        keep.append(i["key"])
    return keep
