"""«Журнал дня», the day journal: what happened on a day, marked on the page with one tap per habit.

A day counts as kept once anything is marked on it, «none of these» included. Only kept days enter comparisons: an
empty day is unknown, never «no habit». Marks describe the day and its evening, so they go with the next morning's
score in «What goes with …» (insights.py). The journal is the person's own report and the page says so.

It lives in data/journal.json next to the store (0600), written atomically under a lock. The demo page keeps its own
file, data/demo-journal.json, so a tap in the demo never touches the real journal.
"""
from __future__ import annotations

import fcntl
import json
import os
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

BACK_DAYS = 14  # a day can be marked up to two weeks later
HABITS = ("alcohol", "late_meal", "late_caffeine", "screen_in_bed", "nap", "sauna", "stress", "ill")
FILE, DEMO_FILE = "journal.json", "demo-journal.json"


def path_for(config, demo: bool = False) -> Path:
    return config.data_dir / (DEMO_FILE if demo else FILE)


def journal(path: Path) -> dict:
    """The kept days, keyed by date. A missing or unreadable file is an empty journal."""
    try:
        data = json.loads(Path(path).read_bytes())
    except (OSError, ValueError):
        return {}
    days = data.get("days") if isinstance(data, dict) else None
    return {day: entry for day, entry in days.items() if kept(entry)} if isinstance(days, dict) else {}


def kept(entry) -> bool:
    return isinstance(entry, dict) and bool(entry.get("marks") or entry.get("none"))


def marked(days: dict, day: str, habit: str):
    """True or False for a kept day, None when the day was not kept."""
    entry = days.get(day)
    return habit in entry.get("marks", []) if kept(entry) else None


def summary(path: Path, today: date) -> dict:
    return {"habits": list(HABITS), "today": today.isoformat(), "back_days": BACK_DAYS, "kind": "reported",
            "days": {day: {"marks": [key for key in HABITS if key in entry.get("marks", [])], "none": bool(entry.get("none"))}
                     for day, entry in sorted(journal(path).items())}}


def mark(path: Path, tz, day, habit=None, value=True, none=None, now: datetime | None = None) -> dict:
    """Sets one habit on a day, or with `none` marks the day as «none of these» (True) or clears it (False).
    Returns the day's entry. A day left with nothing marked is dropped: it is unknown again."""
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(tz).date()
    if not isinstance(day, str):
        raise ValueError("Expected a day as YYYY-MM-DD")
    when = date.fromisoformat(day)
    if when > today or when < today - timedelta(days=BACK_DAYS):
        raise ValueError("The day is outside the journal window")
    if none is None:
        if not isinstance(habit, str) or habit not in HABITS or not isinstance(value, bool):
            raise ValueError("Unknown habit")
    elif not isinstance(none, bool):
        raise ValueError("Expected true or false")
    day = when.isoformat()
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = os.open(path.with_suffix(".lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            data = json.loads(path.read_bytes())
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict) or not isinstance(data.get("days"), dict):
            data = {"days": {}}
        entry = data["days"].get(day) if isinstance(data["days"].get(day), dict) else {}
        if none is not None:
            entry = {"marks": [], "none": none}
        else:
            before = set(entry.get("marks") or [])
            entry = {"marks": [key for key in HABITS if (key in before and key != habit) or (key == habit and value)],
                     "none": False}
        entry["saved_at"] = now.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        if kept(entry):
            data["days"][day] = entry
        else:
            data["days"].pop(day, None)
        save(path, data)
    finally:
        os.close(lock)
    return {"day": day, "marks": entry["marks"], "none": entry["none"]}


def save(path: Path, data: dict) -> None:
    """Write to a temporary file in the same folder, then replace: a crash leaves the old journal or the new one."""
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".journal-", delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True).encode() + b"\n")
            output.flush()
            os.fsync(output.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, path)
        finally:
            if temporary.exists():
                temporary.unlink()
