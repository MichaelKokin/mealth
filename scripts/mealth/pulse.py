"""Live pulse written by the Bluetooth receiver (scripts/pulse): one row per heart-rate notification."""
from __future__ import annotations

import re
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

LIVE_SECONDS = 60
# A receiver may key its samples by the sensor's Bluetooth identifier (a UUID or a hex address) instead of its name.
OPAQUE = re.compile(r"[0-9A-Fa-f:-]{12,}")


def device_name(session) -> str | None:
    """The sensor's name as the receiver wrote it, or None when it wrote only an identifier nobody can read."""
    name = str(session or "").strip()
    return None if not name or OPAQUE.fullmatch(name) else name


def latest(path: Path, now: float | None = None) -> dict:
    if not Path(path).is_file():
        return {"live": False, "reason": "no receiver data"}
    try:
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)) as db:
            row = db.execute("SELECT session, stamp, bpm FROM pulse ORDER BY stamp DESC LIMIT 1").fetchone()
    except sqlite3.Error:
        return {"live": False, "reason": "receiver data unreadable"}
    if not row:
        return {"live": False, "reason": "no samples yet"}
    device, stamp, bpm = row
    age = (now if now is not None else time.time()) - stamp / 1000
    moment = datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat(timespec="seconds")
    return {"live": age <= LIVE_SECONDS, "bpm": bpm, "time": moment, "age_seconds": round(age),
            "source": device_name(device), "via": "Bluetooth Heart Rate (0x180D) on this Mac"}
