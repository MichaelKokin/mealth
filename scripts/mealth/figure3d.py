"""The figure on «About me»: what the page needs to build the 3D body, and the person's own settings for it.

The body itself is built in the page (web/body3d.js), so it can follow a slider live. This module gives it:

    measured  → the newest value of each number the shape uses, with its day, source and kind
    settings  → the base figure (neutral, male or female), a «build» slider, and numbers set by hand on the figure
    state     → for each number: measured, set by hand (a figure preference) or estimated from height, weight and fat

A number set by hand is a figure preference, kept in mealth.json under "figure": it changes only the drawing and never
becomes a measurement. «Save as measurement» on the page goes through `body.entries` like `body add`, as a reported
row with the day and the source.
"""
from __future__ import annotations

from . import body

BASES = ("neutral", "male", "female")
SHAPE_KEYS = ("height", "weight", "body_fat", "neck", "chest", "waist", "hips", "shoulder_width", "upper_arm", "thigh", "calf",
              "foot_length", "sleeve", "inseam")
# The same limits as the page's sliders (web/body3d.js RANGES)
RANGES = {"height": (130, 215), "weight": (35, 180), "body_fat": (4, 55), "neck": (25, 60), "chest": (65, 150), "waist": (50, 160),
          "hips": (65, 160), "shoulder_width": (28, 54), "upper_arm": (18, 55), "thigh": (35, 85), "calf": (24, 55),
          "foot_length": (19, 33), "sleeve": (44, 80), "inseam": (55, 100)}
SAVABLE = tuple(key for key in SHAPE_KEYS if key in body.MEASUREMENTS)  # what «save as measurement» may write


def measured(store, config) -> dict:
    """{metric: {value, unit, day, source, kind}} for the newest row of each number the shape uses."""
    out = {}
    if store is None:
        return out
    for row in store.latest(config.prefer, config.highest):
        if row["metric"] in SHAPE_KEYS:
            out[row["metric"]] = {"value": row["value"], "unit": row.get("unit"), "day": row["day"], "source": row["source"],
                                  "kind": row.get("kind", "measured")}
    return out


def settings(config, demo: bool = False) -> dict:
    saved = config.data.get("figure") or {}
    base = saved.get("base") if saved.get("base") in BASES else ("male" if demo else "neutral")
    build = saved.get("build") if isinstance(saved.get("build"), (int, float)) else 0
    overrides = {key: value for key, value in (saved.get("overrides") or {}).items() if key in RANGES and isinstance(value, (int, float))}
    return {"base": base, "build": max(-1.0, min(1.0, float(build))), "overrides": overrides}


def states(found: dict, overrides: dict) -> dict:
    """measured, manual (set by hand on the figure) or estimated, for every number the shape uses."""
    return {key: "manual" if key in overrides else "measured" if key in found else "estimated" for key in SHAPE_KEYS}


def change(config, values: dict) -> dict:
    """Saves the base, the build and the numbers set by hand. Every value is checked; nothing here touches the store."""
    figure = dict(config.data.get("figure") or {})
    if "base" in values:
        if values["base"] not in BASES:
            raise ValueError("base")
        figure["base"] = values["base"]
    if "build" in values:
        build = values["build"]
        if not isinstance(build, (int, float)) or isinstance(build, bool) or not -1 <= build <= 1:
            raise ValueError("build")
        figure["build"] = round(float(build), 2)
    if "overrides" in values:
        given = values["overrides"]
        if not isinstance(given, dict):
            raise ValueError("overrides")
        clean = {}
        for key, value in given.items():
            if key not in RANGES or not isinstance(value, (int, float)) or isinstance(value, bool):
                raise ValueError(key)
            low, high = RANGES[key]
            if not low <= value <= high:
                raise ValueError(key)
            clean[key] = round(float(value), 1)
        figure["overrides"] = clean
    config.data["figure"] = figure
    config.save()
    return settings(config)


def figure(store, config, demo: bool = False) -> dict:
    found = measured(store, config)
    chosen = settings(config, demo)
    return {**chosen, "measured": found, "state": states(found, chosen["overrides"]), "ranges": RANGES, "savable": list(SAVABLE)}
