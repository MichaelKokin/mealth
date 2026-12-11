"""The chat inbox: lines a chat or a shortcut drops into records/inbox.txt, read by the daily run.

One line per note, in any of the page's languages:

    DIARY 2026-12-10: eaten 2100 kcal, protein 120 g        (the food field's diary line, see food_log.py)
    weight 80.4 kg   ·   вес 80,4   ·   peso 80,4 kg         (optionally with a day: «2026-12-10 weight 80.4»)

Lines that become rows go through the same paths as the page and `food add`; each one is moved, with what came of it,
to data/inbox-done.jsonl, so nothing is read twice. A line that cannot be read stays in the inbox for the person to fix.
"""
from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from . import food_log
from .timeutil import iso, utc_now

WEIGHT = re.compile(r"^\s*(?:(\d{4}-\d{2}-\d{2})\s+)?(?:weight|вес|peso)\s*[:=]?\s*(\d{2,3}(?:[.,]\d)?)\s*(?:kg|кг)?\s*\.?\s*$",
                    re.IGNORECASE)
WEIGHT_LIMITS = (25, 350)
BACK_DAYS = 14


def path_for(config) -> Path:
    return config.records_dir / "inbox.txt"


def weight_rows(day: str, value: float, source: str, tz, now: datetime | None = None) -> list:
    """A weight the person reports (chat, inbox): a reported row in kg, checked like the page's numbers."""
    now = now or utc_now()
    when = date.fromisoformat(day)
    today = now.astimezone(tz).date()
    if when > today or when < today - timedelta(days=BACK_DAYS):
        raise ValueError("window")
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not WEIGHT_LIMITS[0] <= value <= WEIGHT_LIMITS[1]:
        raise ValueError("limit")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("source")
    return [{"metric": "weight", "value": round(float(value), 1), "unit": "kg", "day": day,
             "time": iso(now) if when == today else None, "source": source.strip()[:80], "via": "reported by the person",
             "kind": "reported", "fetched_at": iso(now)}]


def read_line(line: str, tz, source: str, now: datetime | None = None) -> list:
    """The rows one inbox line stands for. ValueError when it is not a line MEALTH can read."""
    now = now or utc_now()
    found = WEIGHT.match(line)
    if found:
        day = found.group(1) or now.astimezone(tz).date().isoformat()
        rows = weight_rows(day, float(found.group(2).replace(",", ".")), source, tz, now)
        return [{key: value for key, value in row.items() if value is not None} for row in rows]
    try:
        return food_log.from_page(line, None, tz, source, via="chat inbox", now=now)
    except food_log.LineError as error:
        raise ValueError(error.reason) from None


def process(store, config, now: datetime | None = None) -> dict:
    """Reads the inbox: {read, rows, left}. The lines it used leave the inbox; the rest stay."""
    path = path_for(config)
    if not path.is_file():
        return {"read": 0, "rows": 0, "left": 0}
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    source = "chat inbox"
    kept, used, rows = [], [], []
    for line in lines:
        try:
            found = [row for row in read_line(line, config.tz, source, now) if row["metric"] not in config.skipped()]
        except ValueError:
            kept.append(line)
            continue
        rows += found
        used.append({"line": line, "rows": len(found), "at": iso(now or utc_now())})
    if rows:
        store.add(rows)
    if used:
        done = config.data_dir / "inbox-done.jsonl"
        fd = os.open(done, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as handle:
            for item in used:
                handle.write(json.dumps(item, ensure_ascii=False) + "\n")
        temporary = path.with_suffix(".tmp")
        temporary.write_text("".join(line + "\n" for line in kept), encoding="utf-8")
        os.replace(temporary, path)
    return {"read": len(used), "rows": len(rows), "left": len(kept)}
