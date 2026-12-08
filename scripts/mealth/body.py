"""Height and tape measurements the person reports: `python3 -m mealth body add --waist 84 --source "tape measure"`.

They become ordinary rows (kind «reported», with the day and the source the person names), so «About me» and «Body»
show them like any other number, and the figure takes its proportions from the latest of each.
"""
from __future__ import annotations

from datetime import date, datetime

from .metrics import MEASUREMENTS
from .timeutil import iso, utc_now

LIMITS = {"height": (50, 250)}  # cm; circumferences from 10 to 250
PLAIN = (10, 250)


def entries(day: str, values: dict, source: str, tz, now: datetime | None = None) -> list:
    now = now or utc_now()
    if date.fromisoformat(day) > now.astimezone(tz).date():
        raise ValueError("The measurement day is in the future")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Say where the measurement comes from, e.g. --source \"tape measure\"")
    rows = []
    for metric in MEASUREMENTS:
        value = values.get(metric)
        if value is None:
            continue
        low, high = LIMITS.get(metric, PLAIN)
        if not low <= value <= high:
            raise ValueError(f"Implausible {metric}: {value} cm")
        rows.append({"metric": metric, "value": round(float(value), 1), "unit": "cm", "day": day,
                     "time": iso(now) if date.fromisoformat(day) == now.astimezone(tz).date() else None,
                     "source": source.strip(), "via": "reported by the person", "kind": "reported", "fetched_at": iso(now)})
    if not rows:
        raise ValueError("Give at least one measurement, e.g. --waist 84")
    return [{key: value for key, value in row.items() if value is not None} for row in rows]
