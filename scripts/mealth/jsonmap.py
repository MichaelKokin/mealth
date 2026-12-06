"""Turn any JSON reply into observations by an explicit mapping, written after looking at a real reply.

Used for Garmin (whose reply fields are in Garmin's own Swagger page) and for any other JSON source. Nothing
is guessed: a field that is missing or not a number is skipped and counted, never invented.

A mapping:
    {"items": "path.to.list" or "", "day": "calendarDate", "time": "optional.path",
     "value": "totalSteps", "metric": "steps", "unit": "steps", "scale": 1}
Paths use dots; a number selects a list index ("dailySleepDTO.sleepScores.overall.value").
"""
from __future__ import annotations

import math
from datetime import date


def get_path(data, path: str):
    if not path:
        return data
    for part in path.split("."):
        if isinstance(data, list) and part.isdigit():
            index = int(part)
            data = data[index] if index < len(data) else None
        elif isinstance(data, dict):
            data = data.get(part)
        else:
            return None
    return data


def apply(reply, mapping: dict, *, source: str, via: str) -> tuple:
    """(observations, skipped) for one reply."""
    items = get_path(reply, mapping.get("items", ""))
    if isinstance(items, dict):
        items = [items]
    rows, skipped = [], 0
    for item in items or []:
        value = get_path(item, mapping["value"])
        day = get_path(item, mapping["day"])
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            skipped += 1
            continue
        try:
            day = date.fromisoformat(str(day)[:10]).isoformat()
        except ValueError:
            skipped += 1
            continue
        row = {"metric": mapping["metric"], "value": round(value * mapping.get("scale", 1), 3),
               "unit": mapping["unit"], "day": day, "source": source, "via": via,
               "kind": mapping.get("kind", "measured")}
        if mapping.get("time"):
            moment = get_path(item, mapping["time"])
            if isinstance(moment, str):
                row["time"] = moment
        rows.append(row)
    return rows, skipped


def outline(data, prefix: str = "", limit: int = 120) -> list:
    """Key paths with a type and a short example, to write a mapping from. Lists show their first item."""
    lines = []

    def walk(value, path):
        if len(lines) >= limit:
            return
        if isinstance(value, dict):
            for key, child in value.items():
                walk(child, f"{path}.{key}" if path else key)
        elif isinstance(value, list):
            lines.append(f"{path or '(top)'}: list[{len(value)}]")
            if value:
                walk(value[0], f"{path}.0" if path else "0")
        else:
            sample = repr(value)
            lines.append(f"{path}: {type(value).__name__} = {sample[:40]}")

    walk(data, prefix)
    return lines
