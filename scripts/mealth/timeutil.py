"""Time parsing that works on the Python 3.9 shipped with macOS."""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone

_FRACTION = re.compile(r"(\.\d+)")


def parse_time(value: str) -> datetime:
    """An aware datetime from ISO 8601 (with Z or an offset) or Apple Health's '2026-12-05 07:42:00 +0100'."""
    if not isinstance(value, str) or not value:
        raise ValueError("Expected a timestamp")
    text = value.strip()
    apple = re.fullmatch(r"(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2}) ([+-]\d{4})", text)
    if apple:
        return datetime.strptime(" ".join(apple.groups()), "%Y-%m-%d %H:%M:%S %z")
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    # Python 3.9 accepts only 3 or 6 fraction digits.
    match = _FRACTION.search(text)
    if match:
        digits = match.group(1)[1:]
        text = text.replace(match.group(1), "." + (digits + "000000")[:6], 1)
    result = datetime.fromisoformat(text)
    if result.tzinfo is None:
        raise ValueError("Timestamp has no time zone: " + value)
    return result


def iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def local_day(moment: datetime, tz) -> str:
    return moment.astimezone(tz).date().isoformat()


def day_end(day: str, tz) -> datetime:
    return datetime.combine(date.fromisoformat(day) + timedelta(days=1), time(), tz)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
